# cabinet-cad

19 英寸插箱参数化 CAD 工具链 v0.2.0：输入一张参数表，直出 3D STEP、主体/前面板 1:1 展开 DXF、两张 GB/T 14689 A3 工程图 PDF、BOM 与 23 条 DFM 校验报告；提供 Windows 一键安装包与试弯 K 因子标定闭环。

面向中小仪器仪表 / 通信 / 工控机箱厂的非标订单场景，把 19 英寸机架标准与折弯、冲裁工艺规则编码为可执行程序，减少重复绘图与漏改。

> **当前状态**：v0.2.0 技术原型，尚无真实工厂验证与商业用户。`params.json` 中的孔位常量为框架示范值，量产前须以 GB/T 19520.16-2015 正式图样与客户图纸逐条复核；K=0.42 为公开数据交叉校准值，`k_factor_calibrated=false` 会持续提示工厂试弯标定。

---

## 目录结构

```
.
├── generator.py               主程序：参数 → 3D STEP / 1:1 展开 DXF / BOM / 校验
├── front_panel.py             参数驱动前面板开孔（显示窗/接口/通风阵/拉手/接地）与 1:1 切割 DXF
├── rules.py                   23 条标准与钣金 DFM 规则库 + 1U–6U 系列扫描
├── drawing.py                 GB/T 14689 A3 1:2 工程图（主体 + 前面板）+ PDF 渲染
├── params.json                示例参数（2U / 深 280 / SECC t=1.5 / 前面板开孔表）
├── requirements.txt           依赖锁定
├── CabinetGen.FCMacro         FreeCAD 宏入口（调用外部生成器并导入 STEP）
├── installer/
│   ├── install.bat            Windows 一键安装（自动建 .venv + 装依赖 + 跑样品）
│   ├── run.bat                Windows 一键生成（改完 params.json 双击即可）
│   ├── build_exe.bat          打包独立 CabinetGen.exe（PyInstaller）
│   └── 使用说明.md            工厂侧操作手册
├── zw3d_plugin/
│   └── CabinetGen.cpp         中望 3D 插件入口骨架（STEP 导入 API 待按本机版本核实）
├── portfolio/
│   ├── index.html             一页作品集
│   └── drawing_preview.png    A3 工程图预览
├── examples/2u/               2U 样例输出（DXF / PDF / BOM / validation.json）
├── samples/
│   ├── sample_index.csv       10 份公开样本采集清单与来源
│   ├── compare.py             参考 STEP 与生成件包络自动比对脚本
│   ├── compare_result.json    3 份 Takachi 公开 STEP 实测比对结果
│   ├── k_factor_sources.csv   15 条公开试弯实测/展开图/标准表出处与反算 K
│   ├── k_factor_calibration.md K 因子标定报告（工艺分簇与误差预算）
│   └── k_calibrate.py         试弯条 DXF 生成 + 实测反算 K 并写回 params.json
├── prospects_channels.csv     目标客户与公开触达渠道清单
└── LICENSE                    MIT（下游 OCCT 等依赖需自行遵守其许可）
```

## 技术栈

| 层 | 选型 |
|---|---|
| 几何内核 | OCCT 8.0.2（经 CadQuery 2.8.0 封装，等厚折弯截面为精确 2D 轮廓拉伸） |
| 参数化建模 | CadQuery 2.8.0（Python 3.13） |
| 2D 工程图 / 展开 | ezdxf 1.4.5（CUT / BEND 图层、折弯线、国标图框与标题栏） |
| PDF 渲染 | ezdxf.addons.drawing + matplotlib（中文字体 Microsoft YaHei / SimHei / Noto Sans SC） |
| CAD 宿主 | FreeCAD 1.0+ 宏；ZW3D 2025+ API 插件（C++ DLL，`VxApi.h` + `zw3d.lib`） |
| 遵循标准 | GB/T 19520.16-2015（IEC 60297-3-100:2008）、GB/T 14689-2008、GB/T 10609.1、GB/T 1804-m、GB/T 1184-K |

## 快速开始

**工厂侧（无需懂 Python）**：双击 `installer/install.bat` 安装一次，之后改完 `params.json` 双击 `installer/run.bat`；或运行 `installer/build_exe.bat` 得到独立 `CabinetGen.exe` 拷贝给工厂。详见 `installer/使用说明.md`。

**开发者侧**：Windows + Python 3.10–3.13 x64。

```bash
pip install -r requirements.txt
python generator.py --params params.json --out out
```

输出（默认 `out/`）：

| 文件 | 用途 |
|---|---|
| `u_channel.step` / `front_panel.step` / `assembly.step` | U 型主体、带开孔前面板、总成 |
| `u_channel_flat.dxf` | 主体 1:1 数控下料展开图（CUT / BEND 图层，含 K / BD 注记） |
| `front_panel_flat.dxf` | 前面板 1:1 切割图（安装腰形槽 + 显示窗/接口/通风阵/拉手/接地孔） |
| `u_channel_drawing.dxf` / `.pdf` | 主体 A3 1:2 工程图，含折弯参数表 BA / BD 与公差要求 |
| `front_panel_drawing.dxf` / `.pdf` | 前面板 A3 1:2 工程图，含安装孔中心距与开孔标注 |
| `bom.csv` | 零件、材料、规格、数量与重量估算（含拉手、接地螺柱） |
| `validation.json` | 23 条规则结果、几何派生值、K 标定状态、1U–6U 系列扫描 |

改参数只需编辑 `params.json` 的 `rack_u`、`depth`、`thickness`、`bend_radius_inner`、`k_factor`、`mount_mode`（`fixed` / `slide_rail`）、`mount_hole_style`（`slot` / `round`）及 `front_panel_features` 后重跑。

**FreeCAD 宏**：在 FreeCAD 中打开 `CabinetGen.FCMacro` 执行即可；若 FreeCAD 内置 Python 没有 CadQuery，设置环境变量 `CABINET_CAD_PYTHON` 指向已安装依赖的 Python 解释器。

**中望 3D 插件**：`zw3d_plugin/CabinetGen.cpp` 已按「项目名 + Init / Exit」导出规则与 `cvxCmdFunc` 命令注册写好骨架；DLL 内的 STEP 导入接口留了 `TODO`，请用官方 `ZW3DAPITeller` 或 `MCP_ZW3DAPISample` 查询本机 ZW3D 版本的确切 cvx 函数后补齐，不要凭猜测填写。

## 校验结果（默认参数）

- 2U / 深 280 / t=1.5 / 内 R=1.5：安装孔 12（7×11 腰形槽）、侧壁通风孔 210、前面板开孔 47（显示窗 120×34 R3、USB-A/RJ45/DB9、10×4 φ4 通风阵、拉手孔 φ8.5、接地孔 φ6.5）、BA=3.3458、BD=2.6542、展开宽 618.29 mm、估算总重 2.93 kg；3 个 STEP 均为 1 个有效实体；23 条规则 0 ERROR / 1 WARN（R19 工厂试弯未标定，属诚实提示）。
- 1U–6U 全系列扫描：展开宽 529.39 → 973.89 mm，均适配 1250×2500 标准板幅，0 ERROR。
- 已用 9 类故意缺陷（孔距漂移、内 R < t、孔桥不足、超出板幅、滑轨模式超宽、圆孔 φ6.6、前面板开孔越界、侵入安装孔安全区、开孔间孔桥不足）验证规则拦截有效。

### K 因子标定（v0.2.0）

收集 15 条公开出处（含 5 条实测/车间标定记录、完整展开图算例与 DIN 6935 标准表），详见 `samples/k_factor_sources.csv` 与 `samples/k_factor_calibration.md`。在 `t=1.5 / R=1.5 / 90°` 下，数据明确分为两个工艺簇：

- **空气折弯（V≈10–12，本产品工况）**：K≈0.42–0.45，BD≈2.58–2.65 mm
- **DIN 6935 / 压底校正**：K=0.325，BD=2.878 mm（单弯差 0.28 mm，不可混用）

出厂默认维持 `K=0.42`（`BA=3.3458, BD=2.6542`）。工厂用 `samples/k_calibrate.py` 折 3 条 100×40 试片并实测反算，`--apply` 写回 `params.json` 后 R19 转 PASS。

### 公开图纸校准记录（v0.1.1）

对照厂商公开 2D 图纸与 EIA-310 / IEC 60297 工程资料（Metcase Combimet 4U、Takachi HYR、Hammond RM 系列、MSTFAB / HiFiMFG 尺寸表）校准了三处，均化为可执行规则：

1. **面板高度**：`44.45n − 0.8 mm`（1U 43.65 / 2U 88.10 / 4U 177.00），与厂商 43.66 / 88.11 / 177.0 一致；涂装与折弯公差下不能直接取满 U 高度。
2. **主体宽度与导轨**：固定安装上限 447.68 mm，滑动导轨上限 444.5 mm；v0.1 默认 447.4 mm 仅适用固定安装，新增 `R16` 防错。
3. **安装孔形式**：方孔立柱配 M6 卡式螺母时，推荐 `7×11 mm` 竖向腰形槽或 `φ7.14` 通孔以吸收机柜导轨公差，新增 `R17` 与腰形槽建模。

注：公开厂商图纸可能含版权/保密声明（如 OKW/Metcase 图纸明确禁止复制与再分发），本项目仅据公开尺寸参数做规则校准，不收录任何厂商原图。

### 公开 STEP 实测比对（samples/compare.py）

已下载并实测 Takachi HYR 系列 1U / 2U / 4U 三份公开 STP（42 个实体，含 5.6 mm 底部橡胶脚垫；比对时扣除脚垫高度）：

| 样本 | 参考包络（扣脚垫） | 本工具生成件 | 高度差 |
|---|---|---|---|
| HYR44-43-23BB (1U×231) | 482.6 × 44.0 × 231.0 | 482.6 × 43.65 × 231.0 | −0.35 mm |
| HYR88-43-33BB (2U×330) | 482.6 × 88.0 × 330.0 | 482.6 × 88.10 × 330.0 | +0.10 mm |
| HYR177-43-23BB (4U×231) | 482.6 × 177.0 × 231.0 | 482.6 × 177.00 × 231.0 | 0.00 mm |

**重要边界**：包络尺寸吻合不代表结构拓扑一致——Takachi 是「挤出铝散热侧板 + 独立顶底/前后板」的 42 件拼装，本工具是「一体折弯钢板 U 型槽 + 冲孔侧壁」的 3 件结构，主体宽 430 vs 447.4、内高 76 vs 85.1 也不相同。因此本工具对标的是**低成本钢板钣金机箱厂**，而非高端铝型材仪器机箱品牌。复现命令见 samples/compare.py 头部。

## 开发约定

- **提交信息**：Conventional Commits + 中文描述，例如 `feat(core): 增加 ...`、`docs: 补 README`、`fix(rules): 修正 ...`。
- **换行策略**：`.gitattributes` 统一文本为 LF，PDF / PNG / STEP 声明为 binary。
- **范围控制**：v0.2 覆盖 19 英寸 U 型插箱主体与参数化开孔前面板、K 因子试弯标定与 Windows 一键包；不触碰核心交易/控制逻辑，不采集任何客户保密图纸。

## 边界与合规

- 孔位、公差与结构尺寸须以正式标准原文和具体客户图纸为准；本工具输出用于加速设计与校核，不能替代持证工程师的图纸审核。
- 商业分发需自行遵守 OCCT（LGPL 2.1 + exception）、CadQuery、ezdxf、matplotlib 的许可要求。
