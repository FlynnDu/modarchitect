# 自动识别固定背景的线性回归

准确组件：`multivariate_linear_training@3`、`multivariate_linear_predict@3`；诊断使用 `research_training_diagnostics@2`。端口、参数和输出见 `manifests/`；旧第二版保持原合同。

训练按封存日期划分，只在训练成员内逐列识别准确常量。原始列保留；模型保存有效特征、常量值、单位、训练成员数量以及留出背景变化。缺值、非有限值、全常量和剩余共线均拒绝。近常量没有自定义阈值。

预测复用该模型的特征集合，不能根据预测批次重新筛选。固定背景不同、单位错误或缺值拒绝；该模型尚未学习这些条件。多地块变化只允许重新训练，并不自动证明跨地块泛化；当前仍按日期留出。

独立验收：

```bash
python components/adaptive_regression/verify.py --profiles components/adaptive_regression/runtime-profiles.json
```

验收资料为明确合成的13训练、4留出记录，验证独立预测和13条拟合诊断。运行器强制非root、无网络、只读根目录与资源限额。镜像摘要和manifest摘要在 `runtime-profiles.json` 中，不接受请求覆盖。

Docker构建上下文为仓库根目录。`BASE_IMAGE` 必须指定已验收第二版样本回归制品的准确OCI摘要；诊断基础镜像必须为第一版诊断制品的准确摘要。基础镜像内包含固定依赖和复用的数学实现，不在运行时连接旧服务。

```bash
docker build --build-arg BASE_IMAGE="$APPROVED_SAMPLE_IMAGE" --build-arg ADAPTIVE_COMPONENT_CODE=multivariate_linear_training -f components/adaptive_regression/Dockerfile .
docker build --build-arg BASE_IMAGE="$APPROVED_SAMPLE_IMAGE" --build-arg ADAPTIVE_COMPONENT_CODE=multivariate_linear_predict -f components/adaptive_regression/Dockerfile .
docker build --build-arg BASE_IMAGE="$APPROVED_DIAGNOSTIC_IMAGE" -f components/training_diagnostics/Dockerfile.v2 .
```

基础镜像身份和本次构建、实际容器验收记录随发布制品归档。依赖不变，不新增Python包。
