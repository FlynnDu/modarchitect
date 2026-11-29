# 本轮部署配置

下文为既有分钟时钟部署基线。2026-11-29本地新增的统一02:00采集、独立维护及分页协议见[统一采样增量合同](collection-timing.md#海豚部署与恢复)。新合同尚未部署，不能直接用新cron替换旧实施的时钟。

迁移至0029，执行更新后的低权限app-grants.sql；API启动检查applications/calendar/retries/daily_training的强制RLS及非所有者访问。先备份，保留0027原数据。

|进程/位置|配置|
|---|---|
|API / Nomad job|原数据库、业务授权、MLGrowth URL及服务认证；`MODARCHITECT_COLLECTION_SESSION_KEY`至少32字符（未设复用workspace签名Key）；准确运行profiles包含诊断制品|
|API + dispatcher|原海豚URL/project/token、source/train工作流及版本；新增`MODARCHITECT_DS_COLLECTION_WORKFLOW`、`MODARCHITECT_DS_COLLECTION_VERSION`|
|Worker job|原`MODARCHITECT_INTERNAL_API`、`MODARCHITECT_WORKER_KEY`、准确制品profiles；新增独立`MODARCHITECT_COLLECTION_TRIGGER_KEY`至少32字符|
|来源Worker/海豚环境|实际weather/soil/satellite提供商配置与访问许可；沿现有SourceSettings合同，不把MLGrowth品种目录接口混为天气来源|
|海豚定时任务|独立分钟驱动、单个SHELL任务；`0 * * * * ?`，Asia/Shanghai；账户时区及调度窗口必须一致；执行用户私有curl配置只含专用触发Key|
|业务后端|服务Key、企业授权、品种/人员及凭证访问校验；MySQL镜像事务；为浏览器签发read/manage单研究短票|

分钟驱动只唤醒持久化日历；来源获取及训练分别由原source/train工作流领取封存输入。每次最多推进20个研究，每研究最多下达500个人工项及50个自动项；重复回调恢复而不复制任务。Web进程没有独立计时器。失败取数保留前次证据，通过业务重试接口明确重试；uncertain先对账。

SHELL脚本（`curl.conf`由密钥管理挂载，用户私有权限0400，配置头为`X-Collection-Trigger-Key`；不得放入工作流公开参数）：

```sh
curl --fail-with-body --config /run/secrets/collection-curl.conf \
  --connect-timeout 10 --max-time 120 \
  -X POST 'http://受限Worker地址/collection-tick' \
  -H 'Content-Type: application/json' \
  --data '{"scheduler_instance_id":"${system.workflow.instance.id}"}'
```

API回查真实实例号、准确project/workflow/version、SCHEDULER触发、逻辑分钟、时区和保留参数；手动运行/伪造逻辑时间不取得定时触发资格。Worker端口仅对可信海豚网络开放。计算容器无网络、只读、普通用户；Docker socket不挂入组件容器。

前端入口：业务后端POST`viewer-sessions`，把响应提供的入口交给已授权用户；短票120秒，兑换为1小时HttpOnly单研究cookie。默认read；manage仅给有实际采集/实施管理权限的用户。浏览器不保存业务服务Key；入口兑换后立即清理地址中的短票。

本地验收使用WSL独立Engine、独立PostgreSQL与DolphinScheduler；外部天气/田间/业务授权为模拟边界。本地镜像重建记录不自动替换生产已登记摘要。上线前必须在目标Worker导入准确诊断镜像及profiles、配置业务授权和提供商，并核验在线分钟计划及目标网络回调。

## 每日训练

实施请求的 `collection.daily_training_time` 为北京时间 `HH:MM`，同时设置 `auto_train=true`。不填时保留首轮自动训练。海豚分钟驱动在到达时刻后每日检查一次截至前一日的资料，缺数据时保存等待原因；合格后封存数据集并提交原训练工作流。重复触发不重复运行。GET 研究的 `/training` 返回 `daily_training` 日周期及准确快照、运行、模型编号。人工页面恢复不能伪造每日调度。
