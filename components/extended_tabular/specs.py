# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:33
# @Author  : Codex
# @File    : specs.py
"""数值表格方法的固定科学配置；目录生成与实际估计器共用。"""

SPECS = {
    "ridge": ("Ridge 岭回归", "linear", {"alpha": 1.0}),
    "lasso": ("Lasso 回归", "linear", {"alpha": 0.01, "max_iter": 10000, "tol": 0.0001}),
    "elastic_net": ("Elastic Net 回归", "linear", {"alpha": 0.01, "l1_ratio": 0.5, "max_iter": 10000, "tol": 0.0001}),
    "pls": ("PLS 偏最小二乘回归", "linear", {"max_components": 2}),
    "pcr": ("PCR 主成分回归", "linear", {"max_components": 2}),
    "additive_spline": ("加性样条回归", "spline", {"n_knots": 4, "degree": 3, "alpha": 1.0, "extrapolation": "constant"}),
    "svr": ("SVR 支持向量回归", "rbf", {"C": 1.0, "epsilon": 0.1, "kernel": "rbf"}),
    "kernel_ridge": ("Kernel Ridge 核岭回归", "rbf", {"alpha": 1.0, "kernel": "rbf"}),
    "knn": ("kNN 近邻回归", "neighbors", {"n_neighbors": 5, "weights": "distance"}),
    "extra_trees": ("Extra Trees 极端随机树", "forest", {"n_estimators": 64, "max_depth": 8}),
    "gradient_boosting": ("GBDT 梯度提升回归", "forest", {"n_estimators": 64, "max_depth": 3, "learning_rate": 0.08}),
    "hist_gradient_boosting": ("直方图梯度提升回归", "forest", {"max_iter": 64, "max_leaf_nodes": 15, "max_depth": 8, "learning_rate": 0.08, "early_stopping": False}),
    "lightgbm": ("LightGBM 回归", "forest", {"n_estimators": 64, "num_leaves": 15, "max_depth": 6, "learning_rate": 0.08}),
    "catboost": ("CatBoost 数值回归", "forest", {"iterations": 64, "depth": 4, "learning_rate": 0.08, "loss_function": "RMSE"}),
    "mlp": ("MLP 多层感知机回归", "network", {"hidden_layer_sizes": [16], "activation": "tanh", "solver": "lbfgs", "max_iter": 2000, "max_fun": 20000, "tol": 0.001}),
}

SEEDED = frozenset({"extra_trees", "gradient_boosting", "hist_gradient_boosting", "lightgbm", "catboost", "mlp"})


def row_limit(algorithm: str) -> int:
    """核方法和近邻冻结参考样本，显式限制二次成本与制品大小。"""
    return 1000 if SPECS[algorithm][1] in {"rbf", "neighbors"} else 10000
