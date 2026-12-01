// 兼容既有业务接入函数；标题、接入说明和插入规则与内置界面使用同一实现。
// inspection 必须来自该准确 definition 的响应；缺新增合同的旧API保留原流程。
import { applyFlowPresentation } from '../../modarchitect/web/designer/flow-overview.js';

export function expandDataEntry(base, inspection, definitionSha256 = null) {
  return applyFlowPresentation(base, inspection, definitionSha256);
}
