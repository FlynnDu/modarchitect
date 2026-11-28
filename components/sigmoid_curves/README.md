# 单因素饱和曲线组件

Gompertz、Richards 各提供独立的 `*_curve_training@1` 和 `*_curve_predict@1`。二者共用观测、采样身份、求解器及模型状态协议，公式身份固定在镜像中。目录合同见 `modarchitect/contracts/sigmoid-curve-components-v1.json`。四份交付清单在 `manifests/`，本机已构建镜像的准确身份在 `runtime-profiles.json`；未推送生产制品仓库。

## 科学合同

| 项目 | 准确行为 |
| --- | --- |
| 方程 | Gompertz：`A exp(-exp(-k(x-x0)))`；Richards：`A[1+ν exp(-k(x-x0))]^(-1/ν)`。下渐近线固定为 0，k>0，Richards 的 ν 在 (0.01,20) 内。 |
| 输入 | 一项实测数值 X 与一项非负实测 Y，同一作物、同一采样尺度，按完整对象及业务日配对；一个数据集最多 1000 行，训练至少 8 个不同 X。 |
| 参数 | A 与 Y 同单位，k 为 X 单位的倒数，x0 与 X 同单位，ν 无量纲。日期仅用于划分训练及留出，不充当环境输入。 |
| 拟合 | X/Y 归一化、有界多初值 `scipy.optimize.least_squares(method="trf")`；拒绝常量、未收敛、达到边界、病态 Jacobian 及饱和段覆盖不足。工程覆盖门槛不代表农业精度通过。 |
| 状态 | `sigmoid_curve_state_v1` 保存准确公式、系数、单位、作物、尺度、训练截止、拟合域、来源、诊断与外推政策。纯 JSON，不使用 pickle。 |
| 独立预测 | 只需要模型与 X，不重新拟合，不要求 Y；保留地块内每个采集点/单株/样方的身份，业务日期须晚于训练截止。 |
| 外推 | 默认拒绝。训练请求显式开启 `allow_extrapolation` 后封存该决定，每条应用记录返回外推标记。 |
| 成果 | 训练输出 `trained_model`、`predictions`、`application_report`；独立预测输出后两项。公共评价服务对同一留出成员计算误差。 |

不预设任意农业关系都符合 S 形，不因模型收敛而放行跨作物、跨尺度或域外应用。当前仅冠层覆盖—LAI 模板第 2 版登记为有条件候选，采用现有点位指标 @1.1.0，与原有四种回归在同一留出成员上比较。跨地点、品种和季节的有效性需独立实测。

## 独立复跑

准确依赖为 Python 3.12 Linux AMD64、NumPy 2.3.5、SciPy 1.16.3；轮包 SHA 位于 `requirements.txt`。Dockerfile 固定基础镜像摘要。构建上下文仅需 `sigmoid_curves/{Dockerfile,requirements.txt,numerics.py,component.py,entrypoint.py}`、`template/file_protocol.py`、`chain_tables.py` 及 `wheels/` 中两个锁定轮包。禁止将私有配置加入上下文。

分别以四个组件代码作为 `COMPONENT_CODE` 构建：

```sh
docker build --network none --platform linux/amd64 \
  --build-arg COMPONENT_CODE=gompertz_curve_training \
  -f sigmoid_curves/Dockerfile -t modarchitect-gompertz-curve-training:1 .
```

其它三个代码为 `gompertz_curve_predict`、`richards_curve_training`、`richards_curve_predict`。新构建得到新摘要时必须重新审核绑定清单和运行配置，不能沿用旧身份。

在能访问 WSL Docker Unix socket、已安装项目 HTTP 客户端依赖的 Linux 环境，从仓库根目录执行：

```sh
python -m components.sigmoid_curves.verify \
  --profiles components/sigmoid_curves/runtime-profiles.json \
  --output /tmp/sigmoid-curves-verification.json
```

此入口复用生产 `ContainerRunner`，无网络、只读根目录、UID/GID 65532、删除全部 capabilities，限制 1 CPU、512 MiB、64 进程及输入输出字节。每次创建独立输入/输出卷并在结束时清理。`examples/` 中两组资料为明确的合成参数恢复案例：两个采集点、26 日、A=7、k=12、x0=0.43，Richards ν=0.65；预测值绝对容差 1e-6、参数相对容差 1e-5。另验收错单位、错尺度、外推、缺标签、估计标签及非法状态共 12 次拒绝；不把这些结果当作田间精度或真实采集验收。

完整设计、关系修订与正式 API 验收见 [接入设计](../../coding/sigmoid-curve-integration-20261126.md)。
