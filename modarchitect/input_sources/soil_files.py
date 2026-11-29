# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 18:26
# @Author  : Codex
# @File    : soil_files.py
"""严格解析 ISRIC 官方原生瓦片索引；不执行 VRT 或重新采样。"""

import math
import re
import xml.etree.ElementTree as ET

from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError
from rasterio.errors import RasterioError
from rasterio.io import MemoryFile
from rasterio.windows import Window

from .transport import ProviderSession, SOIL_FILE_BASE


def _native_crs(text: str) -> None:
    """官方文件以未命名WGS84椭球编码，按完整投影参数核实，不能只比名称。"""
    if "TOWGS84" in text.upper():
        raise ValueError("Soil file declares an unregistered datum transformation")
    crs = CRS.from_wkt(text)
    operation = crs.coordinate_operation
    if (
        not crs.is_projected or crs.is_bound
        or operation is None or operation.method_name != "Interrupted Goode Homolosine"
        or any(p.name not in {"Longitude of natural origin", "False easting", "False northing"} or p.value != 0 for p in operation.params)
        or crs.ellipsoid.semi_major_metre != 6378137
        or not math.isclose(crs.ellipsoid.inverse_flattening, 298.257223563, abs_tol=1e-9, rel_tol=0)
        or crs.prime_meridian.longitude != 0
        or [(a.direction, a.unit_conversion_factor) for a in crs.axis_info] != [("east", 1), ("north", 1)]
    ):
        raise ValueError("Soil file differs from the registered native coordinate reference")


def locate_tile(raw: bytes, coverage: str, longitude: float, latitude: float) -> dict:
    """只选择覆盖目标像元的唯一原生数据源，拒绝重采样、计算和任意路径。"""
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Soil index contains unsupported XML declarations")
    root = ET.fromstring(raw)
    if root.tag != "VRTDataset" or root.findtext("Metadata/MDI[@key='Code_version']") != "v2.0.0":
        raise ValueError("Soil index product differs from SoilGrids 2.0")
    _native_crs(root.findtext("SRS", ""))
    transform = [float(v) for v in root.findtext("GeoTransform", "").split(",")]
    if len(transform) != 6 or not all(math.isfinite(v) for v in transform):
        raise ValueError("Soil index transform is invalid")
    left, dx, rx, top, ry, dy = transform
    if (dx, rx, ry, dy) != (250, 0, 0, -250) or left % 250 or top % 250:
        raise ValueError("Soil index changed the native pixel grid")
    x, y = Transformer.from_crs(4326, "+proj=igh +datum=WGS84", always_xy=True).transform(longitude, latitude, errcheck=True)
    col, row = math.floor((x-left)/250), math.floor((top-y)/250)
    if not (0 <= col < int(root.attrib["rasterXSize"]) <= 200_000 and 0 <= row < int(root.attrib["rasterYSize"]) <= 100_000):
        raise ValueError("Soil reference point is outside the native grid")
    bands = root.findall("VRTRasterBand")
    if len(bands) != 1 or bands[0].attrib != {"dataType": "Int16", "band": "1"}:
        raise ValueError("Soil index must contain one mapped integer band")
    band = bands[0]
    if band.findtext("NoDataValue") != "-32768" or any(n.tag not in {"Metadata", "NoDataValue", "ColorInterp", "ComplexSource"} for n in band):
        raise ValueError("Soil index contains unsupported band operations")
    matches = []
    for source in band.findall("ComplexSource"):
        dst = {k: float(v) for k, v in source.find("DstRect").attrib.items()}
        if not all(math.isfinite(v) for v in dst.values()):
            raise ValueError("Soil index contains nonfinite source bounds")
        if not (dst["xOff"] <= col < dst["xOff"] + dst["xSize"] and dst["yOff"] <= row < dst["yOff"] + dst["ySize"]):
            continue
        if any(v != int(v) for v in dst.values()):
            raise ValueError("Soil index resamples the requested native pixel")
        dst = {k: int(v) for k, v in dst.items()}
        if sorted(n.tag for n in source) != sorted(["SourceFilename", "SourceBand", "SourceProperties", "SrcRect", "DstRect", "NODATA"]):
            raise ValueError("Soil index contains unsupported source operations")
        filename = source.find("SourceFilename")
        relative = filename.text or ""
        pattern = r"\./" + re.escape(coverage) + r"/(tileSG-\d{3}-\d{3})/\1_\d-\d\.tif"
        properties = source.find("SourceProperties").attrib
        width, height = int(properties["RasterXSize"]), int(properties["RasterYSize"])
        if (
            filename.attrib != {"relativeToVRT": "1"} or not re.fullmatch(pattern, relative)
            or source.findtext("SourceBand") != "1" or source.findtext("NODATA") != "-32768"
            or properties["DataType"] != "Int16" or not (0 < width <= 1024 and 0 < height <= 1024)
            or source.find("SrcRect").attrib != {"xOff": "0", "yOff": "0", "xSize": str(width), "ySize": str(height)}
            or (dst["xSize"], dst["ySize"]) != (width, height)
        ):
            raise ValueError("Soil source path, product or native dimensions differ")
        matches.append({"path": relative[2:], "width": width, "height": height,
                        "left": left + dst["xOff"]*250, "top": top-dst["yOff"]*250,
                        "col": col-dst["xOff"], "row": row-dst["yOff"],
                        "window": (left+col*250, top-row*250)})
    if len(matches) != 1:
        raise ValueError("Soil index has missing or ambiguous native coverage")
    return matches[0]


def tile_pixel(raw: bytes, tile: dict) -> int:
    """下载完整有界TIFF，核验原生网格后只读取一个整数像元。"""
    if raw[:4] not in {b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"}:
        raise ValueError("Soil response is not a native TIFF file")
    try:
        with MemoryFile(raw) as memory, memory.open() as dataset:
            if dataset.driver != "GTiff" or dataset.count != 1 or dataset.crs is None:
                raise ValueError("Soil tile is not a single-band GeoTIFF")
            _native_crs(dataset.crs.to_wkt())
            if (dataset.width, dataset.height) != (tile["width"], tile["height"]) or dataset.dtypes != ("int16",) or dataset.nodata != -32768:
                raise ValueError("Soil tile dimensions or mapped integer definition differ")
            expected = (250, 0, tile["left"], 0, -250, tile["top"])
            if any(not math.isclose(a, b, abs_tol=1e-4, rel_tol=0) for a, b in zip(tuple(dataset.transform)[:6], expected, strict=True)):
                raise ValueError("Soil tile changed the native pixel transform")
            pixel = dataset.read(1, window=Window(tile["col"], tile["row"], 1, 1), masked=True)
            if pixel.shape != (1, 1) or bool(pixel.mask.any()) or int(pixel[0, 0]) <= 0:
                raise ValueError("Soil reference pixel is missing or has an ambiguous zero value")
            return int(pixel[0, 0])
    except RasterioError as exc:
        raise ValueError("Soil response is not a valid native GeoTIFF") from exc


def file_pixel(session: ProviderSession, name: str, depth: str, point) -> tuple:
    """使用同一官方产品的索引与原始瓦片，返回完整可复跑证据。"""
    coverage = "%s_%s_mean" % (name, depth)
    index_url = SOIL_FILE_BASE + "/" + name + "/" + coverage + ".vrt"
    index, metadata = session.get(index_url, [])
    try:
        tile = locate_tile(index, coverage, point.longitude, point.latitude)
    except (ET.ParseError, CRSError, AttributeError, OverflowError) as exc:
        raise ValueError("Soil official index metadata is invalid") from exc
    body, evidence = session.get(SOIL_FILE_BASE + "/" + name + "/" + tile["path"], [])
    return tile_pixel(body, tile), tile["window"], (metadata, evidence)
