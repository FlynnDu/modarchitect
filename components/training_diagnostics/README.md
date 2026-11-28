# 训练拟合诊断

准确身份`research_training_diagnostics@1`。仅供执行器诊断实际训练节点，不进入研究方法选择器。输入为该节点原封存观测表、该次模型状态和准确训练组件身份；输出仅包含训练截止前实际成员的拟合值。不再次拟合，不改日期，不放宽独立预测的未来日期约束。

当前适配21种现行方法及5个准确历史修订，详见目录合同`configuration.supported_training_components`。复用原估计器、归一化和曲线求值器；原组件、模板与模型状态不改版。来源摘要、状态格式或组件身份不符时拒绝。诊断结果不能当作留出预测或田间精度证明。

构建上下文以components为根，包含Dockerfile中明确列出的源文件和锁定wheels；无凭据或私有环境。基础镜像及轮包摘要锁定于Dockerfile/requirements.txt。准确本地制品见component.json及runtime-profiles.json；尚未推送生产制品仓库。

在可访问WSL Docker Engine且安装项目HTTP依赖的Linux控制环境，从仓库根目录执行：

```sh
python -m components.training_diagnostics.verify
```

verify使用明确合成的线性状态验证8个训练成员、准确数值、日期和错误来源拒绝；实际组件容器无网络、只读且使用65532普通用户。控制器通过ContainerRunner调用Engine，不向组件挂载Docker socket。

完整源码回归：`python -m pytest -q tests/test_training_diagnostics.py`；26个准确状态适配用例，验证实际训练后只读诊断及不重新拟合。21种现行方法另有实际训练镜像→诊断镜像验收，结果记录于本轮闭环验收文档。原始依赖和模型制品仍各自需要准确登记；有诊断制品不代表全部来源及计算环境已上线。
