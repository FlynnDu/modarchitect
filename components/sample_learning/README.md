# 保留采样对象的回归组件，第 2 修订

四种算法分别提供训练和独立推理组件：多变量线性回归、随机森林、XGBoost、高斯过程。准确合同位于 `modarchitect/contracts/sample-learning-components-v2.json`，八份独立包清单在 `manifests/`，本地准确镜像及清单摘要绑定在 `runtime-profiles.json`。这些镜像已构建验收，尚未推送到公开制品仓库。

每行以地块、作物、种植季、日期及 `sample` 标识。`sample` 包含尺度、父采集点、实际样本编号和品种；点位的样本编号等于采集点编号。旧地块观测不添加空字段。一个模型数据集使用一种目标尺度；同日不同样方、单株或点位不能覆盖、互补拼标签。地块来源可作为其采样对象的背景，来源本身仍保留地块尺度。

训练只用截止日及以前的实测目标，输出模型状态和之后日期的预测。独立推理只读模型及所需因素，不读取目标、不重新训练。状态端口为第 2 版，拒绝将第 1 版模型状态交给本修订。日期划分不代表整地块、整点位或跨季的独立留出。

依赖沿用 `../tabular_learning/requirements.txt` 的准确版本与 SHA。镜像固定 Python 3.12 Linux AMD64，以非 root、无网络、只读根目录及 CPU、内存、进程和字节限额运行。四种方法至少需要 8 条训练行；高斯过程最多 1000 条，其余最多 10000 条，模型状态最多 3.8MB。

在组件根目录准备锁定的离线 wheels 后，从仓库根目录构建并绑定本地制品：

```powershell
foreach ($algorithm in @('multivariate_linear','random_forest','xgboost','gaussian_process')) {
  foreach ($action in @('training','predict')) {
    $code = $algorithm + '_' + $action
    docker build --platform linux/amd64 --network none --build-arg ('COMPONENT_CODE=' + $code) -f components/sample_learning/Dockerfile -t ('modarchitect-closure-' + $code.Replace('_','-') + ':2') components
  }
}
.venv/Scripts/python.exe -m components.sample_learning.bind_images
```

在可连接本机 Docker Unix socket 的独立 Linux 验收环境中运行：

```sh
python -m components.sample_learning.verify --profiles components/sample_learning/runtime-profiles.json --output /results/sample-components.json
```

`examples/` 提供明确的合成资料：一个点位下两个样方、20 个日期、两个恒定目标，常量真值分别为 7cm 和 12cm²，绝对误差容限为 1e-6。验收还拒绝错单位、错尺度及把估计值冒充实测目标。输入不是田间精度证据。完整业务协议与真实调度验收见 `tests/test_collection_sample_contracts.py` 和显式执行的 `tests/test_sample_scheduler_live.py`；后者使用已指定的独立工作流，业务授权及观测资料为模拟。
