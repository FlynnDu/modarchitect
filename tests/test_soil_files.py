# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 18:33
# @Author  : Codex
# @File    : test_soil_files.py
"""官方原始瓦片、同产品回退、原文证据和拒绝边界的行为验收。"""

import base64
from copy import deepcopy
from collections import OrderedDict
import gzip
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import httpx
import pytest
from pyproj import Transformer

from modarchitect.input_sources.soil import SoilGridsSource
from modarchitect.input_sources.soil_files import file_pixel, locate_tile, tile_pixel
from modarchitect.input_sources.transport import ProviderSession, SOIL_FILE_BASE, SourceUnavailable, evidence_body

ROOT = Path(__file__).parent / "fixtures/soilgrids"
INDEX = gzip.decompress((ROOT / "clay_0-5cm_mean.vrt.gz").read_bytes())
TILE = (ROOT / "clay_0-5cm_mean_native.tif").read_bytes()
POINT = SimpleNamespace(longitude=119.872, latitude=50.480)
URL = SOIL_FILE_BASE + "/clay/clay_0-5cm_mean.vrt"


def index_root():
    """保留真实元数据和目标瓦片关系，缩减独立反例需要修改的索引。"""
    root = ET.fromstring(INDEX)
    band = root.find("VRTRasterBand")
    for source in list(band.findall("ComplexSource")):
        if source.findtext("SourceFilename") != "./clay_0-5cm_mean/tileSG-006-067/tileSG-006-067_3-1.tif":
            band.remove(source)
    return root


def test_official_native_tile_preserves_exact_reference_value():
    """真实2020官方栅格原文，独立预期236映射23.6%，非合成科学精度证据。"""
    tile = locate_tile(INDEX, "clay_0-5cm_mean", POINT.longitude, POINT.latitude)
    assert tile["window"] == (10132000, 5587000)
    assert tile_pixel(TILE, tile) == 236


@pytest.mark.parametrize("bad", ["path", "host", "product", "band", "resample", "offset", "scale", "duplicate", "absent", "resolution", "ellipsoid", "prime", "datum_shift", "nodata", "version", "pixel_function"])
def test_index_refuses_unsafe_or_different_scientific_support(bad):
    """HTTP成功不授予错误路径、计算或改变尺度的产品执行资格。"""
    root = index_root()
    band = root.find("VRTRasterBand")
    source = band.find("ComplexSource")
    if bad in {"path", "host", "product"}:
        source.find("SourceFilename").text = {"path": "../clay.tif", "host": "https://evil.invalid/a.tif", "product": "./clay_5-15cm_mean/tileSG-006-067/tileSG-006-067_3-1.tif"}[bad]
    elif bad == "band":
        source.find("SourceBand").text = "2"
    elif bad == "resample":
        source.find("SrcRect").set("xSize", "900")
    elif bad == "offset":
        source.find("DstRect").set("xOff", "120249.5")
    elif bad == "scale":
        ET.SubElement(source, "ScaleRatio").text = "2"
    elif bad == "duplicate":
        band.append(deepcopy(source))
    elif bad == "absent":
        band.remove(source)
    elif bad == "resolution":
        root.find("GeoTransform").text = "-19949750,500,0,8361000,0,-250"
    elif bad == "ellipsoid":
        root.find("SRS").text = root.findtext("SRS").replace("6378137", "6371000")
    elif bad == "prime":
        root.find("SRS").text = root.findtext("SRS").replace('PRIMEM["Greenwich",0]', 'PRIMEM["Paris",2]')
    elif bad == "datum_shift":
        root.find("SRS").text = root.findtext("SRS").replace('PRIMEM', 'TOWGS84[1,2,3],PRIMEM')
    elif bad == "nodata":
        band.find("NoDataValue").text = "0"
    elif bad == "version":
        root.find("Metadata/MDI[@key='Code_version']").text = "v1.0.0"
    else:
        ET.SubElement(band, "PixelFunctionType").text = "evil"
    with pytest.raises(ValueError):
        locate_tile(ET.tostring(root), "clay_0-5cm_mean", POINT.longitude, POINT.latitude)


def test_index_rejects_entities_and_point_outside_coverage():
    """外部实体不解析，海洋或无覆盖点不借用临近瓦片。"""
    with pytest.raises(ValueError, match="XML"):
        locate_tile(b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a/>', "clay_0-5cm_mean", 0, 0)
    with pytest.raises(ValueError, match="coverage"):
        locate_tile(ET.tostring(index_root()), "clay_0-5cm_mean", 0, 0)


@pytest.mark.parametrize("bad", ["left", "top", "width", "height"])
def test_downloaded_tile_must_match_index_grid(bad):
    """索引和TIFF必须共同证明网格及尺寸，不能只有坐标相近。"""
    tile = locate_tile(INDEX, "clay_0-5cm_mean", POINT.longitude, POINT.latitude)
    tile[bad] += 1
    with pytest.raises(ValueError):
        tile_pixel(TILE, tile)


def test_unavailable_wcs_uses_same_official_product_and_full_evidence():
    """通过真正适配器及HTTP边界模拟上游400，验证原文可复跑与单位输入。"""
    requests = []

    def provider(request):
        """只有官方WCS故障和准确索引/瓦片请求有响应。"""
        requests.append(str(request.url))
        if request.url.host == "maps.isric.org":
            return httpx.Response(400)
        return httpx.Response(200, content=INDEX if request.url.path.endswith(".vrt") else TILE)

    session = ProviderSession(httpx.MockTransport(provider))
    try:
        raw, window, evidence = SoilGridsSource(session, {})._pixel("clay", "0-5cm", POINT)
        assert raw == 236 and window == (10132000, 5587000)
        assert [evidence_body(e) for e in evidence] == [INDEX, TILE]
        assert evidence[0]["storage_encoding"] == "gzip"
        assert len(requests) == 3
    finally:
        session.close()


def test_scientific_wcs_error_does_not_switch_transport():
    """错误覆盖身份属于合同失败，不能因为有替代网络通道而忽略。"""
    session = ProviderSession(httpx.MockTransport(lambda r: httpx.Response(200, content=b"wrong coverage")))
    try:
        with pytest.raises(ValueError, match="identity"):
            SoilGridsSource(session, {})._pixel("clay", "0-5cm", POINT)
    finally:
        session.close()


def test_healthy_wcs_remains_the_primary_transport():
    """真实既有单像元制品与明确网格描述成功时，不请求文件服务。"""
    description = b'''<r xmlns:g="http://www.opengis.net/gml/3.2">bdod_0-5cm_mean
      <g:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/152160" axisLabels="x y"/>
      <g:RectifiedGrid><g:origin><g:Point><g:pos>-19948875 8360875</g:pos></g:Point></g:origin>
      <g:offsetVector>250 0</g:offsetVector><g:offsetVector>0 -250</g:offsetVector></g:RectifiedGrid></r>'''
    native = (ROOT.parent / "soilgrids_bdod_native.tif").read_bytes()
    lon, lat = Transformer.from_crs("+proj=igh +datum=WGS84", 4326, always_xy=True).transform(10132375, 5584875)
    calls = []

    def provider(request):
        """仅接受WCS描述与像元两个请求。"""
        assert request.url.host == "maps.isric.org"
        calls.append(request.url.params["REQUEST"])
        return httpx.Response(200, content=description if calls[-1] == "DescribeCoverage" else native)

    session = ProviderSession(httpx.MockTransport(provider))
    try:
        raw, window, _ = SoilGridsSource(session, {})._pixel("bdod", "0-5cm", SimpleNamespace(longitude=lon, latitude=lat))
        assert (raw, window) == (107, (10132250, 5585000))
        assert calls == ["DescribeCoverage", "GetCoverage"]
    finally:
        session.close()


def test_static_file_cache_expires_without_reusing_observation_results(monkeypatch):
    """仅复用固定公开原文，超时重新取数，网络替身默认不共享缓存。"""
    import modarchitect.input_sources.transport as module

    monkeypatch.setattr(module, "_FILE_CACHE", OrderedDict())
    clock, calls = [100], []
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])

    def provider(request):
        """每次实际请求留下计数，响应沿用完整官方索引。"""
        calls.append(request.url)
        return httpx.Response(200, content=INDEX)

    for elapsed, expected in [(0, 1), (100, 1), (301, 2)]:
        clock[0] = 100 + elapsed
        session = ProviderSession(httpx.MockTransport(provider))
        assert not session.shared_files
        session.shared_files = True
        try:
            body, evidence = session.get(URL, [])
            assert body == evidence_body(evidence) == INDEX
            assert len(calls) == expected
        finally:
            session.close()


@pytest.mark.parametrize("bad", ["checksum", "gzip", "bomb", "host", "size", "encoding"])
def test_evidence_rejects_invalid_or_unbounded_compression(bad):
    """压缩只减少保存体积，不降低原文摘要、来源和资源上限。"""
    evidence = {"url": URL, "body_base64": base64.b64encode(gzip.compress(INDEX, mtime=0)).decode(), "storage_encoding": "gzip", "raw_size": len(INDEX), "sha256": sha256(INDEX).hexdigest()}
    if bad == "checksum":
        evidence["sha256"] = "0" * 64
    elif bad == "gzip":
        evidence["body_base64"] = base64.b64encode(b"bad gzip").decode()
    elif bad == "bomb":
        evidence["body_base64"] = base64.b64encode(gzip.compress(b"x"*8_000_001)).decode()
        evidence["raw_size"] = 8_000_001
    elif bad == "host":
        evidence["url"] = "https://evil.invalid/a.vrt"
    elif bad == "size":
        evidence["raw_size"] += 1
    else:
        evidence["storage_encoding"] = "zip"
    with pytest.raises(ValueError):
        evidence_body(evidence)


def test_old_uncompressed_evidence_remains_readable():
    """已归档WCS及气象/卫星证据无需迁移。"""
    assert evidence_body({"body_base64": base64.b64encode(b"old").decode(), "sha256": sha256(b"old").hexdigest()}) == b"old"


@pytest.mark.parametrize("url, size", [(URL, 8_000_001), (SOIL_FILE_BASE + "/clay/a.tif", 2_000_001)])
def test_provider_limits_index_and_pixel_payload_separately(url, size):
    """大索引许可不扩大其他响应的2MB预算。"""
    session = ProviderSession(httpx.MockTransport(lambda r: httpx.Response(200, content=b"x"*size)))
    try:
        with pytest.raises(SourceUnavailable, match="budget"):
            session.get(url, [])
    finally:
        session.close()


@pytest.mark.parametrize("fault", [None, "etag", "weak_tag", "range", "status", "short", "oversize"])
def test_range_download_requires_one_complete_immutable_index(fault):
    """分段仅改变下载方式，不容许错位、截断、超限或跨版本拼接证据。"""
    body = b"a"*1_000_000 + b"tail"

    def provider(request):
        """两段原文按Range返回，逐一注入网络或一致性错误。"""
        first = request.headers["Range"] == "bytes=0-999999"
        tag = 'W/"v1"' if fault == "weak_tag" else '"v2"' if fault == "etag" and not first else '"v1"'
        if not first:
            assert request.headers["If-Match"] == '"v1"'
        total = 8_000_001 if fault == "oversize" else len(body)
        headers = {"ETag": tag, "Content-Range": "bytes %s-%s/%s" % (0 if first else 1_000_000, 999_999 if first else 1_000_003, total)}
        if fault == "range" and not first:
            headers["Content-Range"] = "bytes 0-3/1000004"
        content = body[:1_000_000] if first else b"t" if fault == "short" else body[1_000_000:]
        return httpx.Response(200 if fault == "status" and not first else 206, headers=headers, content=content)

    session = ProviderSession(httpx.MockTransport(provider))
    try:
        if fault:
            with pytest.raises(SourceUnavailable):
                session.get(URL, [])
        else:
            raw, evidence = session.get(URL, [])
            assert raw == evidence_body(evidence) == body
    finally:
        session.close()


def test_tile_never_executes_an_embedded_vrt():
    """像元响应冒充VRT时，在交给GDAL之前拒绝任意外部文件读取。"""
    with pytest.raises(ValueError, match="TIFF"):
        tile_pixel(b'<VRTDataset><SourceFilename>/etc/passwd</SourceFilename></VRTDataset>', {})


@pytest.mark.parametrize("bad", ["xml", "crs", "missing_rect"])
def test_broken_index_reports_a_terminal_worker_validation_error(bad):
    """损坏的上游元数据须进入现有失败回传，不能留待Worker租约过期。"""
    root = index_root()
    if bad == "crs":
        root.find("SRS").text = "invalid WKT"
    elif bad == "missing_rect":
        source = root.find("VRTRasterBand/ComplexSource")
        source.remove(source.find("DstRect"))
    raw = b"<broken" if bad == "xml" else ET.tostring(root)
    session = ProviderSession(httpx.MockTransport(lambda r: httpx.Response(200, content=raw)))
    try:
        with pytest.raises(ValueError, match="metadata is invalid"):
            file_pixel(session, "clay", "0-5cm", POINT)
    finally:
        session.close()
