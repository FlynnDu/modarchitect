# 用一份 CSV 拟合逻辑斯蒂生长曲线

以马铃薯冠层覆盖度为例。人工采集每天记录一次覆盖度。**模型的输入是日期，目标是当天的覆盖度。** 训练会从这些记录中求出三个数，分别说明覆盖度会趋近多少、增长有多快、哪天增长最快。下面沿用生物所上线验收的合成数据，只将覆盖度保留到八位小数。

## 1. CSV 里要填什么

每行是一个地块、作物和种植季在一个业务日的观测。前三列用于确认是同一个研究对象。`business_date` 是日期输入，`canopy_cover` 是人工测得的目标值，填写 **0 到 1 的比例**，例如 42.5% 填 `0.425`。

把下面内容保存为 UTF-8 编码的 `canopy.csv`。平台的研究接口使用标准观测表 JSON，CSV 可作为人工整理和交换格式。接入时把前三列放入观测对象 `object`，日期放入 `business_date`，覆盖度放入 `values.canopy_cover`，列定义的单位用 `fraction`。 [标准观测表合同](../modarchitect/runtime/contracts.py#L38)

```csv
field_ref,crop_code,season_ref,business_date,canopy_cover
demo-field,potato,2026-spring,2026-04-01,0.01859908
demo-field,potato,2026-spring,2026-04-02,0.02692479
demo-field,potato,2026-spring,2026-04-03,0.03880350
demo-field,potato,2026-spring,2026-04-04,0.05556903
demo-field,potato,2026-spring,2026-04-05,0.07887401
demo-field,potato,2026-spring,2026-04-06,0.11059220
demo-field,potato,2026-spring,2026-04-07,0.15254229
demo-field,potato,2026-spring,2026-04-08,0.20597231
demo-field,potato,2026-spring,2026-04-09,0.27084933
demo-field,potato,2026-spring,2026-04-10,0.34520786
demo-field,potato,2026-spring,2026-04-11,0.42500000
demo-field,potato,2026-spring,2026-04-12,0.50479214
demo-field,potato,2026-spring,2026-04-13,0.57915067
demo-field,potato,2026-spring,2026-04-14,0.64402769
demo-field,potato,2026-spring,2026-04-15,0.69745771
demo-field,potato,2026-spring,2026-04-16,0.73940780
demo-field,potato,2026-spring,2026-04-17,0.77112599
demo-field,potato,2026-spring,2026-04-18,0.79443097
demo-field,potato,2026-spring,2026-04-19,0.81119650
demo-field,potato,2026-spring,2026-04-20,0.82307521
demo-field,potato,2026-spring,2026-04-21,0.83140092
demo-field,potato,2026-spring,2026-04-22,0.83719221
demo-field,potato,2026-spring,2026-04-23,0.84119932
demo-field,potato,2026-spring,2026-04-24,0.84396179
demo-field,potato,2026-spring,2026-04-25,0.84586141
demo-field,potato,2026-spring,2026-04-26,0.84716541
demo-field,potato,2026-spring,2026-04-27,0.84805949
demo-field,potato,2026-spring,2026-04-28,0.84867200
demo-field,potato,2026-spring,2026-04-29,0.84909138
demo-field,potato,2026-spring,2026-04-30,0.84937842
```

## 2. 程序怎样从 CSV 求出三个数

```mermaid
flowchart TB
    accTitle: 从 CSV 观测求出曲线参数
    accDescr: 读取一个地块的日期和覆盖度后按时间切分。早段样本用于求三个参数，晚段样本用于检验。新日期代入保存的参数得到预测值。
    csv_input["读取 CSV 日期与覆盖度"] --> split["按日期排序，较早 80% 训练"]
    split --> train["4 月 1–24 日：24 条训练观测"]
    split --> holdout["4 月 25–30 日：6 条留出观测"]
    train --> model["调整曲线，求出 K、r、t₀"]
    model --> validation["预测留出日期，比较覆盖度误差"]
    holdout --> validation
    model --> forecast["新日期 5 月 1 日，算出预测覆盖度"]
```

假设把 **4 月 1 日记为第 0 天**，4 月 11 日就是第 10 天。用日期减去一个固定基准即可得到天数。平台内部用固定日历基准换算，下面的例子从首日计数，方便看懂。两个坐标写法只会平移拐点的数字。 [平台日期换算](../components/field_research/calendar.py)

逻辑斯蒂公式的形状已经定好。程序要填的是 `K`、`r` 和 `t₀` 三个空。

```text
预测覆盖度 = K ÷ [1 + exp(−r × (天数 − t₀))]
```

具体是这样求的：

1. **试一组参数。** 假设趋稳值 `K = 0.80`，增长速率 `r = 0.38／天`，拐点 `t₀` 在第 10 天。第 10 天恰好处于曲线的一半，所以预测是 **40%**。CSV 第 10 天的覆盖度是 **42.5%**，这一条预测低了 **2.5 个百分点**。
2. **把 24 条训练记录都算一遍。** 对每条记录计算「预测值减实测值」，平方后加起来。项目用数值优化调整三个参数，寻找让这笔总误差最小的一组值。4 月 25–30 日的覆盖度留到评价时使用。
3. **保存求出的三个数。** 这份 CSV 得到 `K ≈ 0.85`（趋近 **85%**），`r ≈ 0.38／天`（控制增长快慢），`t₀ ≈ 10`（**4 月 11 日**增长最快）。这三个数字填回同一个公式，就是该示例地块的模型。 [拟合与求值代码](../components/logistic_growth/src/mlgrowth_logistic_growth/core.py#L23)

用这条曲线先预测 4 月 25–30 日，再拿 CSV 中同一天的覆盖度比较。因为示例数据来自一条理想曲线，误差接近零。**5 月 1 日的覆盖度未出现在 CSV 中**。该日是第 30 天，把 30 和训练得到的三个参数代入，预测约 **84.96%**。田间使用时，曲线的适用性取决于实测记录是否覆盖了从增长到趋稳的阶段。

## 3. 用项目组件复跑

把下面代码保存为 `solve_canopy.py`，和 `canopy.csv` 一起放进 `.ops/canopy-example/`。从仓库根目录使用项目虚拟环境运行。脚本演示单地块、单种植季的数值求解，直接调用线上同一实现的拟合与预测函数。

```powershell
.venv/Scripts/python.exe .ops/canopy-example/solve_canopy.py .ops/canopy-example/canopy.csv
```

```python
import csv
import sys
from datetime import date
from pathlib import Path
from statistics import mean

# 从仓库根目录运行，使用项目中的实际拟合与预测函数。
sys.path.insert(0, str(Path("components/logistic_growth/src").resolve()))
from mlgrowth_logistic_growth.core import evaluate_curve, fit_curve

with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as file:
    records = list(csv.DictReader(file))

objects = {(row["field_ref"], row["crop_code"], row["season_ref"]) for row in records}
if len(objects) != 1:
    raise ValueError("此示例要求文件只包含一个地块、作物和种植季")

samples = sorted(
    (date.fromisoformat(row["business_date"]), float(row["canopy_cover"]))
    for row in records
)
if len(samples) < 2 or len({day for day, _ in samples}) != len(samples):
    raise ValueError("需要至少两个不同观测日，每个观测日一条记录")
if any(not 0 <= cover <= 1 for _, cover in samples):
    raise ValueError("冠层覆盖度必须填 0 到 1 之间的比例")

origin = samples[0][0]
cut = max(1, len(samples) * 80 // 100)
training, validation = samples[:cut], samples[cut:]

training_days = [(day - origin).days for day, _ in training]
training_values = [cover for _, cover in training]
model = fit_curve(training_days, training_values)["parameters"]

validation_days = [(day - origin).days for day, _ in validation]
estimates = evaluate_curve(model, validation_days, allow_extrapolation=True)["values"]
mae = mean(abs(estimate - cover) for estimate, (_, cover) in zip(estimates, validation, strict=True))

new_date = date(2026, 5, 1)
new_day = (new_date - origin).days
prediction = evaluate_curve(model, [new_day], allow_extrapolation=True)["values"][0]

print(f"训练 {len(training)} 条，验证 {len(validation)} 条，截止日 {training[-1][0]}")
print(f"K = {model['asymptote']:.4f}，r = {model['rate']:.4f}/天，t0 = {model['inflection']:.4f} 天")
print(f"留出期 MAE = {mae * 100:.6f} 个百分点")
print(f"{new_date} 冠层覆盖度预测 = {prediction:.2%}")
```

运行后会看到以下结果。

```text
训练 24 条，验证 6 条，截止日 2026-04-24
K = 0.8500，r = 0.3800/天，t0 = 10.0000 天
留出期 MAE = 0.000000 个百分点
2026-05-01 冠层覆盖度预测 = 84.96%
```
