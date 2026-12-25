# 粤农知 · 番茄叶片研究室

课程项目围绕两个问题展开。只改变参考图的清晰度，同一张查询叶片的首选病名会不会改变？当首选错误时，检索、逐句核对与追问分别能阻止多少次误判？

## 运行

使用 64 位 Python 3.11～3.13。在 Windows PowerShell 进入本目录执行

```powershell
py -3 -m pip install -r requirements.txt
py -3 -X utf8 -B server.py --open
```

安装后可双击 `start.cmd`，访问 http://127.0.0.1:8876 。其他系统将 `py -3` 换成 `python3`。默认使用离线特征、已采集的 Qwen3 节选和英文原句。可选 60 张样例或上传本地图片，上传图片用本机 ONNX 编码器实时提取特征。图片只在内存中处理。页面标明缓存、现场生成或词面检索模式。只比较五个已知番茄病种，未训练健康叶与未知病害类别。

选 281 号叶片，保持默认粤语问题，比较「5 张清晰」和「第 5 张模糊」。查看数据集标签，再点「灰绿色边缘」模拟补充信息，展开引文和模型原始节选。这个操作演示用户主动纠正，批量追问实验仅在首轮暂缓时触发。样例与正式评测分开。

选择「管理示例」后，系统保留原问题，用固定鉴别问句先判断病种。再点「灰绿色边缘」，可看到晚疫病管理资料和单独列出的第三条原文。选择「无法分辨」会同时暂缓判断和建议。管理意图由关键词识别，否定词只做局部检查。建议以病名为前提，错误病名仍会引出不适用的管理资料。

## 离线复算

```powershell
py -3 -X utf8 -B evaluate.py
py -3 -X utf8 -B challenge.py
py -3 -X utf8 -B audit.py
py -3 -X utf8 -B stress.py
py -3 -X utf8 -B conflicts.py
py -3 -X utf8 -B blind.py
py -3 -X utf8 -B blind.py --report
```

`evaluate.py` 用固定种子 20261225 排除课堂图库的 85 个叶片组，从剩余每类 83 张中抽 25 张组成 5 套不重叠的 5-shot 图库、18 张做验证、40 张做测试。两种图库条件均保留原始查询图。验证距离差的第 30 百分位为主阈值。`results/validation.csv`、`test.csv`、`demo.csv` 和 `summary.json` 分别记录验证集、测试集、演示组与汇总。`test.csv` 的首轮哈希可查 `data/qwen.json`。相同模型输入只生成一次，2,000 行对应 200 张图片，固定问题共 25 种首轮提示。测试标签仅用于统计和单列的模拟观察。

- `top1`、`single`、`dual` 分别是视觉首选、单候选和双候选的首选资料病名。编号与中文节选不符时回退首项，`single_verified` 与 `verified` 记录核验。`quote`、`margin`、`joint` 各自启用引文、距离或联合规则。空串为暂缓。
- `simulated` 与 `direct_noisy` 分别把正确线索和带噪线索直接映射回前二中的病种。`second_turn` 和 `noisy` 分别额外要求模型选对条目且引文通过。四组仅处理 `joint` 暂缓的记录。带噪组用种子 502，按 0.2 概率从其他类别抽取线索，同一叶片复用同一观察，实际替换 34 张，见 `noisy_observation`。这些模拟均由标签构造。
- `challenge.py` 复核 `data/observations.json` 中的 40 次候选次序对照。每个疾病对分别提供两种目标提示并交换顺序。评估任务只涉及类别与节选，不衡量开放式诊断正确率。原始主问题中模型 20 个双候选组合全部选择第一项，首轮的风险变化来自距离阈值。

## 扩展实验与盲评

`stress.py` 在指定病种后，每种病按普通话和粤语各问鉴别和管理。完整库包含 15 条番茄资料与 `data/distractors.json` 中 5 条马铃薯或辣椒资料。缺项库逐题撤去该病种对应用途的所有番茄资料，低覆盖库只保留早、晚疫病的番茄资料。每种配置保留其他作物资料。每次最多返回一条同病名资料，预设作物、病种和用途字段同时一致计为命中。`results/stress.csv` 包含 240 条输出。`results/stress.json` 另列将表 3 所选病名用于管理问题的回放。每病只有一条番茄管理资料，错病种建议率随病名误判而变。

`retrieval.py` 的 `hybrid` 使用等权 BM25 与 E5 余弦，`transfer` 复用报告五的对比学习缩放和八维线性重排参数，`hybrid_guard` 和 `guard` 各自再核对作物及意图。部署在管理路径的是 `guard`。`data/ranker.json` 来自报告五的 `agriculture_heads.json`，未用本项目测试题训练。此处对扩展库全量打分，作物取自字段，标题取作物和病名。`data/retrieval.npz` 保存 20 个查询与 20 个条目的 E5 向量。若已安装本地 E5，可用 `stress.py --encode` 重算。未缓存的自定义管理问题缺少 E5 时使用 BM25 和字段过滤。

`conflicts.py` 从测试集按行取每种首选错、次选对的有序组合首次记录，得到 19 组、18 张不同叶片。按第二名设计口语改写，固定两条主要症状并使用首轮提示。`data/conflicts.json` 保存 38 次 Qwen3 请求与原始回答，`results/conflicts.csv` 按编号与引文复核，未通过时暂缓。可移出生成缓存，在本地服务启动后用 `conflicts.py --collect` 重新采集。每种语言只有五条独特症状，正确选项位置固定。

`blind.py` 生成 [空白评分表](blind/ratings.csv) 与单独的 `blind/key.csv`。表 5 和表 6 的 278 条记录按问题、资料及输出去重后有 122 项。给评阅人分发评分表副本及 [填写说明](blind/说明.md)，独立填写后用 `py -3 -X utf8 -B blind.py --score 已填写.csv` 检查完整性并按原记录汇总。每位评阅人单独导入，保留原始分歧。

持有原始 500 张照片和课堂索引时，可用 `blind.py --photos 路径/tomato.csv 新目录` 校验分组，导出匿名编号的 200 张测试照片和空白观察表。请观察者先独立看图。`blind.py --observations 已观察.csv` 在 633 条首轮暂缓记录上回放，同一叶片共用一次观察，多选、看不清、均未见或与前二不符时继续暂缓。照片采集和文本评分是两项独立任务。

### 复核表 7 和表 8

本次人工盲评由一名评阅人完成。评阅人先逐张观察 200 张隐藏病名和模型输出的照片并记录可见特征，再对 122 道隐藏方法名称和原候选顺序的文本题逐项评分。单人评阅无法估计不同评阅人之间的一致性。

`blind.py --report` 读取 [看图记录](blind/submitted/observations.csv) 和 [已填评分表](blind/submitted/ratings.csv)，核对编号、题面及评分字段后生成 [盲评汇总](results/blind.json)。这两份匿名副本已去除自由备注。复算使用已保存的模型响应。

- 表 7 取 `叶片观察 → 策略`。`joint` 为首轮核验，`direct` 将观察直接映射到前二中的对应病种，`checked` 还要求模型选择和节选通过核对。200 张中 31 张有单一明确特征。模型核验后比首轮多作答 29 次，涉及 13 张叶片，其中 20 次正确、9 次错误。
- 表 8 取 `文本评分 → 去重题面`。122 项中 C、P、H、O 依次为 20、7、42、53 项。`原实验分组` 按 278 条原记录匹配评分，各方法间复用相同输出所获的评分。完整库中过滤后两种方法均有 13 项完全正确、7 项部分正确。各分组计数中未出现的等级或指标记为零。

## 可选的本地生成环境

既有实验使用 Qwen3-1.7B Q4_K_M、llama.cpp b13361 和 multilingual-e5-small 量化 ONNX。`data/models.json` 记录各文件下载网址、大小和 SHA-256。按其中相对路径放进 `models/`，将 Windows 版 llama.zip 解压使 `llama-server.exe` 位于 `models/llama/`，或通过 `YNZ_MODELS` 指定已有的模型根目录。仓库不随附这组约 1.5 GB 的通用模型。当前工作区自动识别报告五的同级模型目录。另开终端启动本地服务

```powershell
./models/llama/llama-server.exe -m ./models/qwen3-1.7b-q4.gguf --alias qwen3-1.7b-local --host 127.0.0.1 --port 8776 -c 8192 -np 2 -t 6 --reasoning off
```

`YNZ_LLM` 可指定兼容的本机地址。未载入 E5 时，自定义问题采用 BM25。没有生成服务时直接呈现资料。需要重新采集时，在项目副本中备份并移出 `data/qwen.json` 和 `data/observations.json`，按 `collect.py`、`challenge.py`、`evaluate.py` 的顺序执行，再重启网页。采集每完成一条就原子保存，重试会跳过已采集项。不同推理环境可能产生不同输出。

## 数据与前期工作

- 课堂报告四的小组成果提供 ResNet12 交叉熵编码器、mini-ImageNet 训练类统计量和演示图组。`data/features.npz` 存有 500 张叶片的两版 640 维特征、叶片分组、标签和课堂索引。`data/encoder.onnx` 为已训练编码器，文件 SHA-256 为 `b782005b7e7f9616497f8fa0b3c9745eed6c63c0b5f8204982db2dad8f98cab3`。本仓库从冻结特征复算期末实验。
- `web/leaves` 含 60 张重新编号的 PlantVillage 番茄叶原始 JPEG。David P. Hughes 与 Marcel Salathé，[数据来源](https://github.com/spMohanty/PlantVillage-Dataset)，[许可 CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)。
- 课堂报告三提供早疫病、晚疫病来源线索，课堂报告五提供粤语农技检索、引文核对思路和本机模型环境。期末版本在 `data/knowledge.json` 中列出五类的 15 条证据，每条保存来源、英文摘录与中文释义。来源为明尼苏达大学推广部及威斯康星大学麦迪逊分校。中文核验比较的是资料译句，英文原文供人工查阅。
- 本次新增五类病害与资料的映射、双候选检索、拒答和追问、图文界面、独立分组的配对实验和次序对照。在本地测试的环境为 Windows、Python 3.13.1、NumPy 2.2.4、ONNX Runtime 1.32.0、Pillow 13.0.0、tokenizers 0.22.2。

`audit.py` 从配对 CSV 复算距离阈值曲线。它使用种子 641，按 200 个查询叶片整体重采样 10,000 次，每次保留同一叶片的五套图库对照，输出净准确率差与改判率的百分位区间。区间以图库和模型固定为条件。
