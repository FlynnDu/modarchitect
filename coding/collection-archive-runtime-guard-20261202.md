# 结构化归档登记表的启动安全检查

## 事实与影响

`DesignStore.verify_runtime_role` 已检查原研究表及 56 张结构化归档表，并确认自动来源快照归档标记列存在。归档目录选择还依赖 `public.research_collection_archive_registrations`；如果迁移不完整或该登记表权限被错误修改，原检查可能放行启动，直到读取目录才失败，或者让应用修改安装及批准标记。

## 最小修改

在现有 `verify_archive_runtime_role` 的同一次元数据检查中纳入登记表。该表必须准确存在于 public schema，应用身份不能属于其 owner 角色，必须具有 SELECT，且不能具有 INSERT、UPDATE、DELETE。登记表是跨研究的版本化安装事实，不给它添加研究行 RLS，也不改变其迁移或登记权限。56 张值表仍保留原 FORCE RLS 和最小追加权限要求。

## 验证方式

在独立、可恢复的真实 PostgreSQL 验收库中，以应用身份调用启动检查；管理员只在该库临时重命名登记表、撤销 SELECT 或分别授予 INSERT / UPDATE / DELETE，检查都必须明确拒绝。每例用 finally 恢复原表名及最小权限，再检查正常启动通过。不用 mock 权限结果，不更改冻结数据，不触及生产、预览或其他验收库。随后重跑本次存储行为测试，确认已存在的真实列、RLS、事务、历史回执和自动来源读取没有回归。

## 验收结果

修改前新增 5 个真实 PostgreSQL 反例全部失败，原因均为启动检查没有拒绝不完整或不安全的登记表状态；不是环境失败。最小修复后，`tests/test_collection_archive_storage.py` 完整运行 **32 passed in 7.35s，0 skip**。登记表缺失、缺 SELECT 和多出 INSERT / UPDATE / DELETE 各项均明确拒绝，逐例恢复后正常启动通过。56 张值表原 FORCE RLS、最小追加权限、真实数值、自动来源 typed 读取、历史回执和事务回滚仍通过。此次修改的两个 Python 文件 Ruff 与文件头检查通过：`checked=2 failed=0 scan_errors=0`。没有变更迁移或数据库结构。

## 规范复核补充：禁止 TRUNCATE

PostgreSQL 的 TRUNCATE 不受行安全策略约束，也不触发 DELETE 行级保护。因此最小追加及登记只读的启动检查还必须明确拒绝应用角色拥有 TRUNCATE，包括继承权限。复用同一次权限查询给 56 张类型表和登记表检查该权限；正式授权脚本原本没有授予此权限，不改迁移或业务框架。新增两个真实 PostgreSQL 反例分别临时授予类型表和登记表 TRUNCATE，先复现启动漏拒，再修复；每例 finally 恢复权限，随后重跑完整存储测试。

两项新增反例在修复前均真实复现 `DID NOT RAISE RuntimeError`；修复后完整存储测试为 **34 passed in 8.25s，0 skip**，这是本轮 34 个唯一测试节点，未将之前 32 项重复累计。类型表和登记表误授 TRUNCATE 均拒绝，撤销后正常检查通过。两个修改 Python 文件 Ruff 与文件头检查再次通过。缺陷关闭，未修改迁移、正式授权或其他业务框架。
