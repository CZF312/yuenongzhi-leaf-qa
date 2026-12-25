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

## 离线复算

```powershell
py -3 -X utf8 -B evaluate.py
py -3 -X utf8 -B challenge.py
py -3 -X utf8 -B audit.py
```

`evaluate.py` 用固定种子 20261225 排除课堂图库的 85 个叶片组，从剩余每类 83 张中抽 25 张组成 5 套不重叠的 5-shot 图库、18 张做验证、40 张做测试。两种图库条件均保留原始查询图。验证距离差的第 30 百分位为主阈值。`results/validation.csv`、`test.csv`、`demo.csv` 和 `summary.json` 分别记录验证集、测试集、演示组与汇总。`test.csv` 的首轮哈希可查 `data/qwen.json`。相同模型输入只生成一次，2,000 行对应 200 张图片，固定问题共 25 种首轮提示。测试标签仅用于统计和单列的模拟观察。

- `top1`、`single`、`dual` 分别是视觉首选、单候选和双候选的首选资料病名。编号与中文节选不符时回退首项，`single_verified` 与 `verified` 记录核验。`quote`、`margin`、`joint` 各自启用引文、距离或联合规则。空串为暂缓。
- `simulated` 表示已知正确类别线索且只要求进入前二的理想对照。`second_turn` 在此基础上要求模型选对条目且引文通过。`noisy` 对每张测试叶片以 0.2 概率替换为其余类别之一，种子 502，同一叶片复用同一观察，实际替换 34 张。三者都属于按标签构造的提示情景，未采集农户回答。
- `challenge.py` 复核 `data/observations.json` 中的 40 次候选次序对照。每个疾病对分别提供两种目标提示并交换顺序。评估任务只涉及类别与节选，不衡量开放式诊断正确率。原始主问题中模型 20 个双候选组合全部选择第一项，首轮的风险变化来自距离阈值。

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
