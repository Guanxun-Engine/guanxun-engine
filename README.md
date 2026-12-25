# 观讯引擎 · Guanxun Engine

面向多市场的新闻研究工作台。可按国家、品牌和时间范围设置采集任务，对照季度指标查找新闻证据，复核 NPS 异动原因并导出报告。

[▶ 观看 35 秒中文演示](https://github.com/lu666by/guanxun-engine/raw/refs/heads/main/docs/walkthrough.mp4) · [查看原图](docs/create-task.jpg)

[![新建抓取任务，选择市场、时间范围和 AI 模型](docs/create-task.jpg)](https://github.com/lu666by/guanxun-engine/raw/refs/heads/main/docs/walkthrough.mp4)

演示沿用《观讯引擎操作说明书》的中文配音和界面画面。前 15 秒介绍工作台菜单，随后以日本市场为例，演示如何命名任务、选择国家、设置日期和抓取模式。

## 交付版工作流

1. 在「NPS 归因分析」上传看数表，核对品牌、波次、人群和题号。可补充交叉表、问卷和原声。
2. 选择新闻批次或联网补查。BM25 匹配主题与词项，E5 计算段落语义相似度，NLI 核查新闻方向。缺少 E5 时使用词面检索。
3. 生成和单组补搜默认启用综合归因与严格原声复核。符合条件时会向配置的模型服务发送题目、汇总指标和原声片段，可能产生费用。请仅使用有权处理的数据。
4. 复核大面归因及七列二级指标大表，导出 Word、Excel，或按提示分批复制到飞书。图下说明可作为普通文字编辑。

## 可选本地模型

按下表准备文件，放在 `新闻网站/models/<目录>/<修订号>/`。模型授权和文件以各自发布方为准。

| 目录 | 修订号 | 文件 |
| --- | --- | --- |
| [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | `614241f622f53c4eeff9890bdc4f31cfecc418b3` | tokenizer.json、model_qint8_avx512_vnni.onnx |
| [mdeberta-v3-base-xnli](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli) | `8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c` | tokenizer.json、config.json、model_quantized.onnx |

## 操作手册

在工作台左下角点 **帮助**，可直接观看 21 节带字幕和配音的教程。也可以[下载单文件操作手册](https://github.com/lu666by/guanxun-engine/raw/refs/heads/main/新闻网站/static/guide/manual.html)，用浏览器离线打开。手册内置画面和音频，不需要另行下载素材。

## 在 Windows 上运行

使用 Python 3.12，在仓库根目录执行以下命令。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r 新闻网站/requirements.txt
.\启动新闻网站.cmd
~~~

浏览器会打开 http://127.0.0.1:8003/ 。在「帮助」中可查看建任务的步骤或返回本仓库。动态网页采集需要 Edge 或 Playwright Chromium。首次使用请自行配置来源、账号和模型服务。公开版中的 Azure 地址为占位符。

## 原生计算扩展

Python 负责网站、任务调度、采集、AI 接口、数据读取和报告展示。扩展通过 Cython 连接 Python、C++17 和 Rust。

| 功能 | 实现 |
| --- | --- |
| 新闻去重 | C++ 按网址、来源和标题分组，用品牌和日期索引筛选候选，再用并查集合并重复事件 |
| 文本相似度 | C++ 按 Unicode 码点匹配连续文本块，保留原有重复字符过滤规则。Rust 识别多语言字符区间，Cython 生成有序词频 |
| 批量检索 | C++ 为同批段落建立倒排索引并缓存向量长度，复用索引计算各项指标的加权余弦相似度 |
| 指标分析 | C++ 计算显著性、升降方向、分组差异、NPS 极值和异动得分，Python 组织业务规则和报告文案 |

推荐使用 64 位 Python 3.12。Windows 可安装 Visual Studio Build Tools 的 C++ 桌面开发组件以及匹配平台的 Rust 工具链。激活虚拟环境后，从仓库根目录执行以下命令。

~~~powershell
python -m pip install setuptools Cython==3.1.6
$env:GX_RUST = 'on'
python 新闻网站/build_native.py build_ext --inplace
python -B -c "import sys; sys.path.insert(0,'新闻网站'); import gx_native as g; print(g.__file__, g.HAS_RUST)"
Push-Location 新闻网站
python -m unittest discover -s tests -p test_native_parity.py
Pop-Location
python 新闻网站/tests/compare_native.py
~~~

在 Windows x64 上也可将环境变量 GX_ZIG 指向 zig.exe，使用 Zig 0.13 的 C++ 前端构建。GX_RUST 默认自动检测 rustc，设置为 off 时使用 C++ 与 Python 分词，设置为 on 时找不到 rustc 会明确报错。不编译时由 Python 实现接管。更换 Python 版本或架构后需重新构建并重启程序。

对照测试使用合成数据。新闻抓取、联网模型响应和邮件发送的耗时不在计算测试范围内。源码仓库不包含生产账号、各市场业务配置或本地模型权重。
