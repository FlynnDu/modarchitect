# 部署配置（0.5.10）

当前采用两个公共时钟：每天02:00采集、每小时第15分钟维护，时区均为 `Asia/Shanghai`。准确协议见[统一采样合同](collection-timing.md#海豚部署与恢复)。0.5.10修复配置界面，不改变0.5.9时间合同。升级时先处置旧实施兼容，不可改写已封存日历。

迁移至0029，执行更新后的低权限app-grants.sql；API启动检查applications/calendar/retries/daily_training的强制RLS及非所有者访问。先备份，保留0027原数据。

|进程/位置|配置|
|---|---|
|API / Nomad job|原数据库、业务授权、MLGrowth URL及服务认证；`MODARCHITECT_COLLECTION_SESSION_KEY`至少32字符（未设复用workspace签名Key）；准确运行profiles包含诊断制品|
|API + dispatcher|原海豚URL/project/token、source/train工作流及版本；`MODARCHITECT_DS_COLLECTION_WORKFLOW/VERSION`对应日采集，`MODARCHITECT_DS_MAINTENANCE_WORKFLOW/VERSION`对应维护；两个准确工作流不同且在线|
|Worker job|原`MODARCHITECT_INTERNAL_API`、`MODARCHITECT_WORKER_KEY`、准确制品profiles；新增独立`MODARCHITECT_COLLECTION_TRIGGER_KEY`至少32字符|
|来源Worker/海豚环境|实际weather/soil/satellite提供商配置与访问许可；沿现有SourceSettings合同，不把MLGrowth品种目录接口混为天气来源|
|海豚日采集|cron `0 0 2 * * ?`，Asia/Shanghai，调用Worker `/collection-tick`，`purpose=collection`；获取前一业务日资料|
|海豚维护|cron `0 15 * * * ?`，Asia/Shanghai，同一Worker入口，`purpose=maintenance`；恢复待处理日历和训练，不是每小时重新采集全部成功资料|
|业务后端|服务Key、企业授权、品种/人员及凭证访问校验；MySQL镜像事务；为浏览器签发read/manage单研究短票|

来源获取及训练由原source/train工作流领取封存输入。Worker按研究分页，每研究每批人工最多500项、自动最多50项，继续游标处理后续研究；重复回调恢复而不复制任务。Web进程没有独立计时器。失败重试和欠采按统一合同，uncertain先对账。无collection_timing的旧实施保留封存解释，旧分钟驱动只作显式兼容过渡，不是新部署默认。

SHELL脚本（`curl.conf`由密钥管理挂载，用户私有权限0400，配置头为`X-Collection-Trigger-Key`；不得放入工作流公开参数）：

```sh
curl --fail-with-body --config /run/secrets/collection-curl.conf \
  --connect-timeout 10 --max-time 120 \
  -X POST 'http://受限Worker地址/collection-tick' \
  -H 'Content-Type: application/json' \
  --data '{"scheduler_instance_id":"${system.workflow.instance.id}","purpose":"collection"}'
```

以上为日采集请求，维护工作流的purpose改为maintenance。API回查真实实例号、准确project/workflow/version、SCHEDULER触发、逻辑时间、时区和purpose；手动运行/伪造时间不取得定时触发资格。Worker端口仅对可信海豚网络开放。计算容器无网络、只读、普通用户；Docker socket不挂入组件容器。

前端入口：业务后端POST`viewer-sessions`，把响应提供的入口交给已授权用户；短票120秒，兑换为1小时HttpOnly单研究cookie。默认read；manage仅给有实际采集/实施管理权限的用户。浏览器不保存业务服务Key；入口兑换后立即清理地址中的短票。

上线前在目标Worker导入准确诊断镜像及profiles、配置业务授权和提供商，核验两个在线日程及实际回调。逐文件比较本地、制品和线上；真实新建入口分别检查未保存、保存回读及历史字段状态。模拟外部边界、真实来源、真实调度和尚未到来的正式时间点分别记录，不以镜像构建成功代替验收。

## 每日训练

实施请求的 `collection.daily_training_time` 为北京时间 `HH:MM`，同时设置 `auto_train=true`。维护回调在约定时刻之后检查截至前一日的资料；实际发起时间取决于成功回调和队列，不保证精确到指定分钟。缺数据保存等待原因，合格后封存数据集并提交训练。

已约定每日训练时，手动initial-training也使用同一每日周期；并发/重复不能产生第二轮。未配置每日训练的旧实施保留首轮行为。GET研究的`/training`回读准确周期、快照、运行与模型，已经封存的内容不覆盖。

## 每日数据集构建

启用已发布摘要的研究使用第三个独立工作流。沿用上面的单个 SHELL 任务、回调地址和私有配置，将请求的 `purpose` 改成 `overview`，实例号仍引用海豚内置 `${system.workflow.instance.id}`。关闭自动重试，回调超时按全部分页的实际预算配置，每页 Worker 读取 API 的上限为 900 秒。未知结果先查实例、租约和已发布代次。

1. 在 Research API 配置专用的 `MODARCHITECT_DS_OVERVIEW_WORKFLOW`、`MODARCHITECT_DS_OVERVIEW_VERSION`。在 `MODARCHITECT_OVERVIEW_STUDIES` 登记获准研究 ID，启用 `MODARCHITECT_READINESS_REFRESH=1`、`MODARCHITECT_READINESS_DIRECT=1` 和 `MODARCHITECT_GROWTH_DIRECT=1`。API 的海豚项目与令牌账号需要能够回查实际工作流实例、项目参数和账号时区。
2. 默认上海时区每天 03:00，海豚 cron 为 `0 0 3 * * ?`。需要调整时同步修改海豚日程和 API 的 `MODARCHITECT_DS_OVERVIEW_TIME`，格式严格为 24 小时制 `HH:MM`。例如 `04:05` 使用 `0 5 4 * * ?`。配置只校验逻辑触发时刻，实际计时由海豚承担。
3. 上线前调用 `require_collection_schedule(purpose="overview")` 核验唯一在线日程和有效期。等待真实定时实例，检查 Worker 完成页数及已发布摘要代次。手工启动不能替代定时验收。阻断或过期时查询和训练均不得现场重算，停用时先下线独立日程，再按研究关闭刷新与提交。
