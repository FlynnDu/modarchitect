# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:33
# @Author  : Codex
# @File    : estimators.py
"""训练固定估计器并导出有界数值状态；独立推理不恢复 Python 对象。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import warnings

import numpy as np
from scipy.interpolate import BSpline
from sklearn.exceptions import ConvergenceWarning

from .specs import SPECS


def estimator(algorithm: str, features: int, rows: int, seed: int):
    """内部固定工厂只接受获准算法，不接收模块地址或任意参数。"""
    from sklearn.cross_decomposition import PLSRegression
    from sklearn.decomposition import PCA
    from sklearn.ensemble import ExtraTreesRegressor, GradientBoostingRegressor, HistGradientBoostingRegressor
    from sklearn.kernel_ridge import KernelRidge
    from sklearn.linear_model import ElasticNet, Lasso, LinearRegression, Ridge
    from sklearn.neighbors import KNeighborsRegressor
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import SplineTransformer
    from sklearn.svm import SVR

    settings = dict(SPECS[algorithm][2])
    factories = {
        "ridge": lambda: Ridge(**settings), "lasso": lambda: Lasso(**settings),
        "elastic_net": lambda: ElasticNet(**settings),
        "pls": lambda: PLSRegression(n_components=min(2, features, rows - 1), scale=False),
        "pcr": lambda: make_pipeline(PCA(n_components=min(2, features, rows - 1), svd_solver="full"), LinearRegression()),
        "additive_spline": lambda: make_pipeline(SplineTransformer(n_knots=4, degree=3, include_bias=False, extrapolation="constant"), Ridge(alpha=1.0)),
        "svr": lambda: SVR(**settings, gamma=1.0 / features),
        "kernel_ridge": lambda: KernelRidge(**settings, gamma=1.0 / features),
        "knn": lambda: KNeighborsRegressor(**settings, algorithm="kd_tree", n_jobs=1),
        "extra_trees": lambda: ExtraTreesRegressor(**settings, n_jobs=1, random_state=seed),
        "gradient_boosting": lambda: GradientBoostingRegressor(**settings, random_state=seed),
        "hist_gradient_boosting": lambda: HistGradientBoostingRegressor(**settings, min_samples_leaf=5, random_state=seed),
        "mlp": lambda: MLPRegressor(**settings, random_state=seed),
    }
    if algorithm == "lightgbm":
        from lightgbm import LGBMRegressor

        return LGBMRegressor(**settings, n_jobs=1, random_state=seed, verbosity=-1, min_child_samples=5,
                             deterministic=True, force_col_wise=True)
    if algorithm == "catboost":
        from catboost import CatBoostRegressor

        return CatBoostRegressor(**settings, thread_count=1, random_seed=seed, verbose=False,
                                allow_writing_files=False, task_type="CPU")
    return factories[algorithm]()


def _sklearn_tree(tree) -> list:
    """导出 sklearn 固定版本数值树，不保留任意类或执行符号。"""
    return [[-1 if tree.children_left[i] == -1 else int(tree.feature[i]), float(tree.threshold[i]),
             int(tree.children_left[i]), int(tree.children_right[i]), float(tree.value[i, 0, 0])]
            for i in range(tree.node_count)]


def _light_tree(root: dict) -> list:
    """把纯数值 LightGBM 树转为共同的索引树，拒绝类别分裂。"""
    result = []

    def append(node: dict) -> int:
        """生成父先子后的有限无环树，保留准确阈值。"""
        index = len(result)
        result.append(None)
        if "leaf_value" in node:
            result[index] = [-1, 0.0, -1, -1, float(node["leaf_value"])]
        else:
            if node["decision_type"] != "<=":
                raise ValueError("Categorical tree splits are not supported")
            left, right = append(node["left_child"]), append(node["right_child"])
            result[index] = [node["split_feature"], float(node["threshold"]), left, right, 0.0]
        return index

    append(root)
    return result


def _cat_tree(tree: dict) -> list:
    """数值对称树的第 d 个分裂决定叶索引第 d 位。"""
    result, splits, leaves = [], tree.get("splits") or [], tree["leaf_values"]
    if any(split["split_type"] != "FloatFeature" for split in splits):
        raise ValueError("Only numeric CatBoost models are supported")

    def append(depth: int, leaf: int) -> int:
        """展开最多四层的对称树，所有索引由内部构造。"""
        index = len(result)
        result.append(None)
        if depth == len(splits):
            result[index] = [-1, 0.0, -1, -1, float(leaves[leaf])]
        else:
            split = splits[depth]
            left, right = append(depth + 1, leaf), append(depth + 1, leaf | (1 << depth))
            result[index] = [split["float_feature_index"], float(split["border"]), left, right, 0.0]
        return index

    append(0, 0)
    return result


def export(algorithm: str, model, features: int) -> dict:
    """按已声明状态族导出，线性复合模型用基向量精确提取整体映射。"""
    family = SPECS[algorithm][1]
    if family == "linear":
        intercept = float(np.asarray(model.predict(np.zeros((1, features)))).ravel()[0])
        coefficients = np.asarray(model.predict(np.eye(features))).ravel() - intercept
        return {"coefficients": coefficients.tolist(), "intercept": intercept}
    if family == "spline":
        transform, regression = model.steps[0][1], model.steps[1][1]
        return {"splines": [{"t": b.t.tolist(), "c": b.c.tolist(), "k": b.k} for b in transform.bsplines_],
                "coefficients": regression.coef_.tolist(), "intercept": float(regression.intercept_)}
    if family == "rbf":
        return {"reference": (model.support_vectors_ if algorithm == "svr" else model.X_fit_).tolist(),
                "dual": np.asarray(model.dual_coef_).ravel().tolist(), "gamma": 1.0 / features,
                "intercept": float(model.intercept_[0]) if algorithm == "svr" else 0.0}
    if family == "neighbors":
        return {"reference": model._fit_X.tolist(), "targets": model._y.tolist(), "k": 5}
    if family == "network":
        return {"weights": [w.tolist() for w in model.coefs_], "biases": [b.tolist() for b in model.intercepts_]}
    if algorithm == "extra_trees":
        trees, bias, weight, single = [_sklearn_tree(t.tree_) for t in model.estimators_], 0.0, 1.0 / 64, True
    elif algorithm == "gradient_boosting":
        trees = [_sklearn_tree(t[0].tree_) for t in model.estimators_]
        bias, weight, single = float(model.init_.constant_[0, 0]), 0.08, True
    elif algorithm == "hist_gradient_boosting":
        trees = [[[-1 if n["is_leaf"] else int(n["feature_idx"]), float(n["num_threshold"]),
                   -1 if n["is_leaf"] else int(n["left"]), -1 if n["is_leaf"] else int(n["right"]), float(n["value"])]
                  for n in stage[0].nodes] for stage in model._predictors]
        bias, weight, single = float(model._baseline_prediction[0, 0]), 1.0, False
    elif algorithm == "lightgbm":
        trees = [_light_tree(t["tree_structure"]) for t in model.booster_.dump_model()["tree_info"]]
        bias, weight, single = 0.0, 1.0, False
    else:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "numeric-model.json"
            model.save_model(str(path), format="json")
            raw = json.loads(path.read_text(encoding="utf-8"))
        trees = [_cat_tree(t) for t in raw["oblivious_trees"]]
        weight, bias = float(raw["scale_and_bias"][0]), float(raw["scale_and_bias"][1][0])
        single = True
    return {"trees": trees, "bias": bias, "weight": weight, "float32": single}


def fit(algorithm: str, x: np.ndarray, y: np.ndarray, seed: int) -> dict:
    """拟合仅接收训练矩阵；收敛失败不能保存为已训练成果。"""
    model = estimator(algorithm, x.shape[1], len(x), seed)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            model.fit(x, y)
        except ConvergenceWarning as exc:
            raise ValueError("Estimator did not converge within its fixed budget") from exc
    state = export(algorithm, model, x.shape[1])
    expected = np.asarray(model.predict(x)).ravel()
    actual = predict(algorithm, state, x)
    if not np.allclose(actual, expected, rtol=1e-7, atol=1e-8):
        raise ValueError("Exported numeric state differs from the fitted estimator")
    return state


def _array(value, shape: tuple) -> np.ndarray:
    """在状态信任边界限制维度、数值及数组尺寸。"""
    if any(type(item) not in {int, float} for item in np.asarray(value, dtype=object).flat):
        raise ValueError("State arrays require numeric values, not booleans or strings")
    result = np.asarray(value)
    if result.dtype.kind not in "if" or result.shape != shape or not np.isfinite(result).all():
        raise ValueError("Invalid numeric state dimensions or values")
    return result.astype(float)


def _forest(state: dict, x: np.ndarray) -> np.ndarray:
    """统一有界树求值器，逐树验证无环与单父关系。"""
    if set(state) != {"trees", "bias", "weight", "float32"} or type(state["float32"]) is not bool:
        raise ValueError("Invalid forest state fields")
    bias, weight = _array([state["bias"], state["weight"]], (2,))
    trees = state["trees"]
    if not isinstance(trees, list) or not 1 <= len(trees) <= 64:
        raise ValueError("Invalid forest tree count")
    values = x.astype(np.float32) if state["float32"] else x
    result = np.full(len(x), bias)
    for tree in trees:
        if not isinstance(tree, list) or not 1 <= len(tree) <= 511:
            raise ValueError("Invalid forest node count")
        nodes = _array(tree, (len(tree), 5))
        reached = {0}
        for index, (feature, threshold, left, right, value) in enumerate(nodes):
            if feature == -1 and left == right == -1:
                continue
            if (feature != int(feature) or not 0 <= feature < x.shape[1]
                    or left != int(left) or right != int(right) or left == right
                    or not index < left < len(tree) or not index < right < len(tree)
                    or left in reached or right in reached):
                raise ValueError("Invalid or cyclic forest topology")
            reached.update((int(left), int(right)))
        if len(reached) != len(tree):
            raise ValueError("Forest contains unreachable nodes")
        indices = np.zeros(len(x), dtype=int)
        for _ in range(10):
            current = nodes[indices]
            active = current[:, 0] >= 0
            if not active.any():
                break
            ids = np.flatnonzero(active)
            rows = current[active]
            indices[active] = np.where(values[ids, rows[:, 0].astype(int)] <= rows[:, 1], rows[:, 2], rows[:, 3]).astype(int)
        else:
            raise ValueError("Forest exceeds declared depth")
        result += weight * nodes[indices, 4]
    return result


def predict(algorithm: str, state: dict, x: np.ndarray) -> np.ndarray:
    """只执行固定数值表达，不导入状态中的符号、不拟合、不联网。"""
    family, p = SPECS[algorithm][1], x.shape[1]
    if family == "linear":
        if set(state) != {"coefficients", "intercept"}:
            raise ValueError("Invalid linear state fields")
        return x @ _array(state["coefficients"], (p,)) + _array([state["intercept"]], (1,))[0]
    if family == "spline":
        if set(state) != {"splines", "coefficients", "intercept"} or len(state["splines"]) != p:
            raise ValueError("Invalid spline state fields")
        columns = []
        for index, spline in enumerate(state["splines"]):
            if set(spline) != {"t", "c", "k"} or type(spline["k"]) is not int or spline["k"] != 3:
                raise ValueError("Invalid spline order")
            t, c = _array(spline["t"], (10,)), _array(spline["c"], (6, 6))
            if np.any(np.diff(t) <= 0):
                raise ValueError("Spline knots must increase")
            columns.append(BSpline(t, c, 3)(np.clip(x[:, index], t[3], t[-4]))[:, :-1])
        return np.column_stack(columns) @ _array(state["coefficients"], (5 * p,)) + _array([state["intercept"]], (1,))[0]
    if family in {"rbf", "neighbors"}:
        required = {"reference", "dual", "gamma", "intercept"} if family == "rbf" else {"reference", "targets", "k"}
        if set(state) != required or not 1 <= len(state["reference"]) <= 1000:
            raise ValueError("Invalid reference state")
        reference = _array(state["reference"], (len(state["reference"]), p))
        coefficients = _array(state["dual"] if family == "rbf" else state["targets"], (len(reference),))
        if family == "rbf":
            gamma, intercept = _array([state["gamma"], state["intercept"]], (2,))
            if gamma != 1.0 / p:
                raise ValueError("Kernel parameter differs from the fixed contract")
        elif type(state["k"]) is not int or state["k"] != 5 or len(reference) < 5:
            raise ValueError("Invalid neighbor count")
        outputs = []
        for start in range(0, len(x), 128):
            block = x[start:start + 128]
            # 直接差分避免重复样本的范数相减误差改变零距离判定。
            distances = np.sum((block[:, None, :] - reference[None, :, :]) ** 2, axis=2)
            if family == "rbf":
                outputs.extend((np.exp(-gamma * distances) @ coefficients + intercept).tolist())
            else:
                nearest = np.argsort(distances, axis=1, kind="stable")[:, :5]
                d = np.sqrt(np.take_along_axis(distances, nearest, axis=1))
                zero = d == 0
                weights = np.divide(1, d, out=np.zeros_like(d), where=d != 0)
                weights = np.where(zero.any(axis=1)[:, None], zero.astype(float), weights)
                outputs.extend(((weights * coefficients[nearest]).sum(axis=1) / weights.sum(axis=1)).tolist())
        return np.asarray(outputs)
    if family == "network":
        if set(state) != {"weights", "biases"} or len(state["weights"]) != 2 or len(state["biases"]) != 2:
            raise ValueError("Invalid network state")
        hidden = np.tanh(x @ _array(state["weights"][0], (p, 16)) + _array(state["biases"][0], (16,)))
        return (hidden @ _array(state["weights"][1], (16, 1)) + _array(state["biases"][1], (1,))).ravel()
    return _forest(state, x)
