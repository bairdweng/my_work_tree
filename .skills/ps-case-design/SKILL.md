---
name: ps-case-design
description: 手机壳 UV 打印图案设计 + 抖店商品主图批量导出。当用户发来一张图（山、汽车、关公、国风素材，多来自小红书）说"设计个手机壳""做商品图""放到公用图上""出商品图""导出主图""改标题"时使用。两段式：①在 Photoshop 母版 公用图.psb 里把图案定稿（切图、底部对齐、避开摄像头安全区、一般不加文字）；②保存后到 毛笔字-新.psd 改黑色主图的主标题，再把 22 个底色组逐个导出成 1000×1000 商品图。也用于继续改上一版、调安全区、换文案、补字体。
---

# 手机壳图案设计 + 商品主图导出

> **技能源 / 安装（硬规则，2026-12-16 归位）**：本技能的可写源是 `~/Desktop/my_work_tree/.skills/ps-case-design/`（随 `sync.sh` 快照同步）；本机 `.user_skills/ps-case-design/` 是 `my_work_tree/install-skills.sh` 的安装产物（安装后带 `.installed-by` 仓库标记）。**改技能只改仓库源，不要只改安装副本**，否则下次 `sync.sh down` / 重装会被覆盖；需要本机立即生效时按 `work-tree-sync` 的两次确认跑 `install-skills.sh`，不要手写 `.installed-by`。Photoshop MCP 能力总表见 `references/photoshop-mcp/SKILL.md`。

## 两段式总览

| 阶段 | 在哪做 | 产出 |
|---|---|---|
| ① 壳图案定稿 | `公用图.psb`（1716×3528 @600dpi） | 透明底壳图案，铺满、无文字、峰顶/边缘干净 |
| ② 商品主图 | `毛笔字-新.psd`（1000×1000 @150ppi） | 一组 1000×1000 JPG，一个产品一个文件夹 |

**顺序不能反**：先把 公用图.psb 存盘，再进 毛笔字-新.psd 导出，否则主图里还是上一版图案。

## 硬资产

| 东西 | 位置 |
|---|---|
| 壳图案母版 | `/Users/baird/Desktop/mobile_case/公用图.psb` |
| 主图母版 | `/Users/baird/Desktop/mobile_case/毛笔字-新.psd` |
| PS 应用 | `/Applications/Adobe Photoshop 2025`（26.1.0） |
| MCP 客户端 | `<workspace>/ps-mcp/psc.mjs`（封装 `scripts/ps.sh`） |
| PS MCP 官方技能（能力总表） | 本技能内 `references/photoshop-mcp/SKILL.md`（源自 `@immersive-media-technologies/photoshop-mcp-imt@1.1.4`，含蒙版/抠图/导出等 8 篇专题）；同名副本也被客户端注册为独立技能 `ps` |
| 导出脚本 | `scripts/export_main.sh` |

`<workspace>` = `/Users/baird/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace`。

**两个母版都不写盘**，除非用户明确说"保存公用图"。

## 字体（第一件事，别跳）

模板文案层用的是 **阿里巴巴普惠体 3.0**，`AlibabaPuHuiTi_3_105_Heavy`（主标题）与 `AlibabaPuHuiTi_3_65_Medium`（副标题）：

- 2026-12 已把 10 个字重装到 `~/Library/Fonts/`，PS 重启后可见
- 装完必须 **重启 Photoshop** 才会加载（PS 只在启动时扫字体）
- 缺字体时**一编辑文字就弹"缺少字体"框，脚本被判 8007「用户取消了操作」**——这就是标题改不进去的真正原因
- 另一类"缺字体"是命名差异：`PingFang-SC-Medium` / `PingFang-SC-Heavy` 实际对应系统苹方；苹方没有 Heavy 字重，用 `PingFangSC-Semibold` 顶

自查脚本（返回 `[MISS]` 的才是真缺）：见本文件末「附录：字体自查」。

## 通道：先查官方 photoshop-mcp 技能，再动手

**Photoshop 自动化的能力边界以官方技能为准，不要靠猜工具名/反复试 Action Manager。** 每次涉及 PS 操作前：

1. 先读本技能内 `references/photoshop-mcp/SKILL.md`（官方路由表），按任务打开 `references/photoshop-mcp/references/*.md`——抠图/蒙版/选区看 `selection-masking.md`，批量导出看 `batch-export.md`，以此类推。
2. 用**门面工具**而不是直接戳 135 个底层原子工具：`ps_get_state` → `ps_get_layers` → `ps_do {operation,args}` / `ps_recipe {name,args}` / `ps_batch`；不确定有哪些操作就跑一次 `ps_catalog`（按分类列全，含参数名）。
3. 门面覆盖不到的文字层/复杂历史逻辑，再走下面的 ExtendScript；`ps_execute_script` 只在没有对应 operation 时用，且**不要重试已报 `command_unavailable` 的操作**（那是文档状态问题，先 `ps_get_layers` 换目标/解锁/复制层）。
4. 调用仍走 `scripts/ps.sh <tool> '<json>'` 或 `node psc.mjs <tool> '<json>'`（已处理 cwd 与 `HOME` 覆盖，不覆盖会 EACCES）。门面示例：

```bash
scripts/ps.sh ps_get_state '{}'
scripts/ps.sh ps_catalog '{}'                      # 列全部 operation 分类
scripts/ps.sh ps_do '{"operation":"select_subject","args":{}}'
scripts/ps.sh ps_recipe '{"name":"remove_background","args":{"feather_px":1}}'
```

> 旧文档里的 `photoshop_*` 原子名（如 `photoshop_create_layer_mask`）仍可经 `psc.mjs` 调用，但门面的 `ps_do`/`ps_recipe` 有统一错误归类、选区回读和历史状态，优先用门面。

**ExtendScript**（文字层、图层显隐、批量导出）——门面/脚本都不顺时的主力兜底：

```bash
osascript -e 'tell application "Adobe Photoshop 2025" to do javascript file POSIX file "/tmp/x.jsx"'
```

**每条 JSX 开头必写**（否则缺字体弹窗直接中断）：

```javascript
var old=app.displayDialogs; app.displayDialogs=DialogModes.NO;
// ... 干完活
app.displayDialogs=old;
```

切文档别用 `app.activeDocument=d` 直接赋值，按名字找再赋：

```javascript
var d=null; for(var i=0;i<app.documents.length;i++)
  if(app.documents[i].name.indexOf("毛笔字")===0) d=app.documents[i];
app.activeDocument=d;
```

## ① 壳图案定稿（公用图.psb）

### 图层语义

- `日照金山_山体切图` — 图案主体（智能对象）
- `文案_落款` — 落款文字，**默认隐藏**；壳图案一般**完全不加文字**（用户明确要求过）
- 20+ 个历史方案组（山河明月/无畏征途/关羽/九色鹿…）全部隐藏，只作参考
- `华为红色`、`图层 1`（黑底）、`图层 3`（满红）**必须隐藏**，否则导出 alpha 变全画布

### 置入图案：画布同尺寸时，置入后什么都不做

- `executeAction(charIDToTypeID("Plc "), ...)` 置入与画布同像素的图案后，**绝不要再 resize / translate**
- **`ArtLayer.bounds` 返回的是"不透明内容的紧致边界"，不是图层矩形**。1716×3528 的图案置入后会报 `@0,836 -> 1716,3528`（836 = 人像顶部羽化起点），这是**正确状态**，不是被压扁
- 踩过的坑：把这个 836 误读成"高度被压成 2692 / 76.3%" → 反复 resize+translate → 真把图案纵向拉长 1.31 倍，头顶越过 1380 安全线被摄像头挡住；后来又用"预拉伸再让它压回"的补偿，更糟。正确修法只有一条：**删层、重新置入、不做任何变换**
- `layer.resize(pct)` 是有效的等比缩放（会连续累计），但**它不是用来"修正"这个 2692 的**
- 核对方法：duplicate 文档 → 删掉除图案层外的所有层 → `saveAs(PNG)`（保留透明）→ 用 Python 比对 alpha 行范围，应与设计稿一致（本图 836 → 3527）
- 删层报「命令"删除"当前不可用」= 图层被锁，先 `L.allLocked=false; L.positionLocked=false; L.pixelsLocked=false` 再 `remove()`

#### Plc 不稳，优先用 duplicate（2026-12 实测）

`Plc ` 会继承上一次自由变换的状态，同一脚本**连续跑两次结果可能不同**：同尺寸图案第二次跑出 `@-277,2913 -> 1212,5044`（错位 + 非等比压扁）。稳的写法是跨文档复制：

```javascript
var src=app.open(new File("/tmp/guanyu_Df.png"));
var nl=src.layers[0].duplicate(d, ElementPlacement.PLACEATBEGINNING);  // 同分辨率下 1:1，不缩放
src.close(SaveOptions.DONOTSAVECHANGES);
```

- **绝对禁止用 `bounds` 做定位**：它是内容 bbox，拿它 `translate(-b[0], -b[1])` 会把图案推到左上角。bounds 只用来"读"和"核对"，不用来算位移
- 除非图案内容顶边本来就是 0（满幅），否则**永远不要主动 translate**
- 写盘前先 `cp 公用图.psb /tmp/公用图_backup_$(date +%H%M).psb`，置入错位时能一键回滚
- 写盘后必做三件核对：① 导出核对图 bbox 与设计稿一致；② `np.unique(alpha) == [0,255]`；③ 与设计稿 `max rgb diff == 0`

### 图层结构：一个产品一个顶层文件夹，元素分层（2026-12-16 用户硬性要求）

**每个产品在 `公用图.psb` 里必须独占一个顶层图层组（文件夹），该产品的所有层都放在组内，禁止散落在顶层。** 换产品/重做时只动这一个组，不污染母版，也方便用户整体显隐、挪位、归档。

组名 = `<产品前缀>_<主题>`，如本次 `关羽_过关签`；组内固定：

```
[G] 关羽_过关签
      ├─ 关羽_图案      ← 主体，完整像素 + 图层蒙版（见下「蒙版是硬性要求」）
      ├─ 关羽_吉语签    ← 点缀，独立层（签/旗/光效等），可单独关/挪/换文案
      ├─ 关羽_印章      ← 点缀，独立层
      └─（可选）关羽_文字 ← 文案，默认隐藏
```

- 组名和层名统一用产品前缀（`关羽_`/`日照金山_`）；脚本查找时**先按组名定位 `LayerSet`，再在 `group.layers` 内找子层**，不要只在 `doc.layers` 顶层搜（归组后顶层搜不到子层）
- 建组：`var g=d.layerSets.add(); g.name=组名;`，再 `layer.move(g, ElementPlacement.PLACEATEND)` 按 图案→点缀→印 的顺序移入；移动层后索引变化，**每次按名字重新查找**，不要缓存索引
- 历史方案组（`组 1`/`日照金山`/`关羽` 等）保持隐藏、不要删；新片场用新组，不复用、不拆散旧组
- **点缀（印章、落款、小字、吉语签、战旗、光效）绝不拼进图案 PNG**：拼进去就无法单独关闭、调整、换色，也没法只给某个色组用；每个点缀一个独立像素层
- 印章层是 132×132 小图，跨文档 `duplicate` 后落在 `(0,0)`，再按下方 translate 纠偏到目标位（本次签尾印位 `1496,2440`；旧版 `1462,2308`）

#### 改层的三个坑（2026-12 实测）

**① `ArtLayer.translate` 的符号是反的**：传 `translate(1462,2308)` 会把图层移到 `(-1462,-2308)`，直接飞出画布。稳定写法是传负值 + 事后迭代纠正：

```javascript
var bb=L.bounds, dx=1462-Number(bb[0]), dy=2308-Number(bb[1]);
L.translate(-dx,-dy);                                  // 符号反向，所以取负
for(var t=0;t<4;t++){                                  // 兜底：读 bounds 纠偏
  var c=L.bounds, cdx=1462-Number(c[0]), cdy=2308-Number(c[1]);
  if(Math.abs(cdx)<1&&Math.abs(cdy)<1) break;
  L.translate(cdx,cdy);
}
```

**② 删层不能在遍历里删**：`d.layers[k].remove()` 之后索引全变，下一轮引用失效，抛「错误 45 对象无效」；更麻烦的是错误发生在**文档已被改了一半**的时刻，内存里的文档处于半成品状态。正确做法是先关掉内存中的文档再重开，然后用"每次重新查找"的循环删：

```javascript
for(var i=app.documents.length-1;i>=0;i--)
  if(app.documents[i].name.indexOf("公用图")===0) app.documents[i].close(SaveOptions.DONOTSAVECHANGES);
var d=app.open(new File("/Users/baird/Desktop/mobile_case/公用图.psb"));
var guard=0;
while(guard++<20){
  var idx=-1;
  for(var k=0;k<d.layers.length;k++) if(d.layers[k].name.indexOf("关羽_")===0){ idx=k; break; }
  if(idx<0) break;
  d.activeLayer=d.layers[idx];
  d.layers[idx].remove();
}
```

**③ 置入用的 PNG 要带 dpi**：`Image.save(p, dpi=(600,600))`。跨文档 duplicate 虽按像素 1:1，但带不上 dpi 时 PS 可能按物理尺寸换算。落位后必须读 bounds 核对：图案应是内容框（如 `84,1385 -> 1631,3521`），不是满幅。

#### 蒙版是硬性要求（2026-12-16 用户明确：「一定要用蒙版」）

**禁止把抠图结果物理删像素后直接交付。** 图案层必须保留完整 RGB 像素，用**图层蒙版**承载抠图轮廓，边缘错了用黑/白画笔在蒙版上擦/补即可恢复，不能用橡皮擦直接擦图层（破坏性、擦不回）。

标准素材准备（Python 侧）：

1. 抠图只生成一张灰度 mask（白=保留、黑=去掉，边缘允许 ≤1px 抗锯齿灰阶供编辑），**RGB 始终用未删背景的完整缩放原图**；合成 `RGBA` 时把 mask 写进 alpha，但透明区 RGB 不清零。
2. 按红线排版后导出同画布 `*_mask_rgba.png`（600dpi），跨文档 `duplicate` 进产品组。
3. 在 PS 里把透明度转成图层蒙版（见下），转换后图层本身不透明、缩略图旁出现蒙版缩略图，即成功。
4. **印刷导出前**再把蒙版/alpha 二值化（UV 无半透明）；PSD 母版里保留可编辑灰阶蒙版不影响，二值化只发生在导出的印刷 PNG/JPG。

#### 建蒙版的标准通道（先查 `references/photoshop-mcp/references/selection-masking.md`）

**✅ 首选门面 `ps_do`（选区 → 蒙版），不要一上来手写 Action Manager：**

```bash
# 1) 选中图案层（精确名、深度优先）
scripts/ps.sh ps_do '{"operation":"select_layer_by_name","args":{"name":"关羽_图案"}}'
# 2) 造选区（任选其一；选区是一次性状态，create_layer_mask 后会被取消）
scripts/ps.sh ps_do '{"operation":"select_subject","args":{}}'          # PS AI 主体选区
scripts/ps.sh ps_do '{"operation":"feather_selection","args":{"pixels":1}}'
scripts/ps.sh ps_do '{"operation":"get_selection_bounds","args":{}}'   # 每步后回读确认
# 3) 由当前选区生成"显示选区"图层蒙版
scripts/ps.sh ps_do '{"operation":"create_layer_mask","args":{}}'
# 其它：delete_layer_mask / apply_layer_mask（会烘焙，慎用）/ apply_gradient_mask /
#       create_clipping_mask；save_selection {channel_name} 可把选区存成 Alpha 通道
```

- 整图去底可直接用配方 `ps_recipe remove_background {feather_px:0–20, use_generative:false}`：自动解锁背景层、原生移除→选择主体→色彩范围兜底，合并成一个历史状态并把层改名 `Subject`；**用前不要预先栅格化/复制/隐藏**。国画浅云/宣纸留白可能被它当背景删掉，关羽这类素材优先用本地灰度 mask，别盲目 `select_subject`。
- **蒙版不会出现在 `ps_get_layers` 里**（官方明确）。验证只能：`ps_export_frame {path}` 导出当前视图肉眼看，或临时隐藏蒙版下方各层；也可让用户在图层面板确认层缩略图旁出现黑白蒙版。`ps_get_state` 的 `activeLayer` 同样不报告蒙版。
- 想让蒙版 = **本地自定义灰度 mask**（我们 Python 算的 `*_mask.png`）：`save_selection` 只能存 PS 内已有选区，而"从 Alpha 通道/外部图载入选区"官方口径是 UI（选择→载入选区）或 `ps_execute_script`；UXP 桥连通时也可用 `ps_uxp batchplay`。这条没走通前，兜底是人工点 `图层→图层蒙版` 或把 mask 贴进蒙版通道，不要假装脚本已成功。
- 本次（2026-12-16）直接调原子 `photoshop_create_layer_mask` 曾返回 `Layer mask created from selection`，但因无选区回读、AM 读蒙版被禁，**未能自动证实蒙版内容**；以后按上面 `get_selection_bounds` + `export_frame` 闭环验证，不能只看工具返回文案。

**❌ 已确认不通、别反复试的路：**

- ExtendScript `executeAction("Mk  ", Nw=Chnl, Usng=...)`、`layerMaskFromTransparency`、`runMenuItem(revealAll/revealSelection)`、AM `slct` 选 userMask 通道、`executeActionGet` 读层描述符 → 「该功能可能无法在这个版本使用」/「非法参数 参数2」。
- `setd` 载入图层透明选区：`transparencyEnum` 必须用 `stringIDToTypeID`（不能用 `charIDToTypeID`，长 ID 会得到坏类型）；即便改对，本机仍报「参数2 缺少必需值 (layerID)」，未走通。
- `ps_uxp`（batchPlay/script）：需先在 PS 里手动打开 `插件 → Photoshop-MCP-IMT Bridge` 面板（每次启动 PS 一次），否则报 `UXP bridge is not connected`。打开后它是完整 batchPlay 通道，可作为自定义 mask 灌蒙版的后续方案。
- `osascript` System Events 点菜单 → `-1719 不允许辅助访问`；`omni_device_use(gcu)` → `macOS system permissions were not granted`。要 GUI 自动化需在 系统设置→隐私与安全性→辅助功能/屏幕录制 授权宿主并重启。

**兜底：人工点一下（100%）**：脚本选中层后，用户点 `图层 → 图层蒙版 → 从透明区域`（或图层面板底部添加蒙版按钮）。可用 `interaction.request_action(type=appControl, app_id=...)` 请用户接管这一步。

**待验证的免授权文件方案**：`pytoshop` 生成带 user layer mask 的单层 PSD 再 `duplicate` 进母版；或 Alpha 通道 + DOM `Selection.load(channel)` 载入选区后交 MCP `create_layer_mask`。跑通后把脚本补到 `scripts/` 并写回本节。

> 历史做法「带 alpha 普通像素层 + 橡皮擦/画笔修」只能作为蒙版转换前的临时态，不是交付形态；用户明确要求可恢复，最终必须落到图层蒙版。注意：若图层 PNG 自带 alpha，再叠蒙版是"alpha×蒙版"双重显隐；要做到"完整不透明 RGB + 单一蒙版"，置入时用无 alpha 的完整 RGB 图，再由选区/通道生成蒙版。

### 按红线算缩放（必做）

- **缩放要用"图案内容的最高点"算，不是人物头顶**：关羽这类素材刀头/披风/旗杆都比头顶高很多，按头顶算会让刀尖插进摄像头区（实测刀尖 842，越线 538px，预览里被摄像头盖住看不出来）
- 流程：先量内容 bbox（`ys.min()`），再 `k=(3528-1380-8)/(ys.max()-ys.min())`，缩放后内容底对齐 3528、水平按内容居中；留 8px 余量抵消重采样外扩
- **重采样（LANCZOS/BICUBIC）一定会引入半透明边缘**，缩放后必须重新二值化：`alpha = where(alpha>127, 255, 0)`，最终 `np.unique(alpha)` 必须只有 `[0, 255]`
- 交付前固定三查：`alpha` 只有 0/255、`ys.min() >= 1380`、写盘后 re-export 比对 `diff pixels == 0`

### 布局规则

1. **底部对齐 `bottom = 3521`**（出血位，留 7px 吃打印缩边；不是 3528 画布底）
2. **顶部安全区是红线（用户反复强调，必须严格守住）**：摄像头模块实测 `x 354–1379, y 185–1320`，**任何图案内容不得出现在 y < 1380**。这是硬约束不是建议——用户明确说过"安全区域是红线""必须记住"。每版图案交付前都要程序校验：`np.where(alpha>0)[0].min() >= 1380`，不满足就不能交付
3. **满版铺满**：允许左右出血（用户要"看不到空边"），超出自动裁切
4. 图案过高会被摄像头盖住 → 放大后用"山体内容高 ≈1924、峰顶 y≈1412"这种量级卡

### 切图（核心坑）

**不要用 PS「选择主体」**——雪山/高光图会把亮面挖穿。用 Python（`scripts/cut_subject.py` 或内联）：

- 判天空：`sky = (B > 0.55*R) & (V > 55)`，**只从顶部一行泛洪**（从四边泛洪会漏进底部暗岩石，抠出大洞）
- 天空里被山体包住、面积 <6000 的孤岛按颜色相似度删掉
- 边缘用 `MinFilter` 内缩 4–5px 剥掉轮廓上一圈**天空紫边**（白边/紫边的真正来源），再用内部颜色向外生长 6–10px 去污染
- alpha 0.5 硬阈值 + 0.6–0.8 高斯做抗锯齿
- 峰顶 V 形豁口：颜色分区 + 只保留最大连通域 + 与老切图局部合并（峰顶 ±200×420 区域用新 alpha）

#### 国画 / 宣纸底素材（关羽这类）：纸色泛洪法

人物画的白袍、白胡子、浅色鞋底都是"低饱和高亮"，任何"按颜色判背景"的写法都会把它们挖穿。稳的是 **纸色 + 从四边连通**，只删"和画布边缘连在一起"的纸：

```python
paper = np.median(np.concatenate([arr[:8].reshape(-1,3), arr[-8:].reshape(-1,3),
                                  arr[:,:8].reshape(-1,3), arr[:,-8:].reshape(-1,3)]), axis=0)
bgish = np.linalg.norm(arr - paper, axis=2) < 42      # 可能是纸
# 从四边 BFS 泛洪，只保留与边缘连通的 bgish
```

要点：

- **别用 `ImageDraw.floodfill`**：Pillow 11 上静默不生效（实测连跑 4 次图像一像素未变，`thresh` 0/10 都一样）。直接 numpy + `collections.deque` 手写 BFS，714×1280 约 1 秒
- 泛洪后 `MedianFilter(5)` 去毛刺，再删面积 <400 的孤立连通块（右下角常有小红书水印碎点）
- 结果 alpha 天然是干净的 0/255，人物内部的白袍、白布、高光全部保留
- 校验：`(alpha>0).mean()` 落在 0.4–0.55 之间算正常；接近 1.0 说明泛洪没连通（纸色估错或阈值太小）

#### 「底部平口」先怀疑自己的排版

图案底边出现一条水平的直切口（鞋底、刀尖、裙摆同时被削平），**第一反应不是素材被截，而是自己的 `top/bottom` 硬对齐把它拉到了画布边**。核对方法：把原图直接打开看一眼四边，素材被截的特征是"切口延伸出画面外"，排版失误的特征是"切口正好落在 3521/3528"。

这次就是后者：素材完整，是把人物底部硬拉到出血位削掉的。改成按内容真实高度等比缩放后，鞋底、刀尖、袍摆三处同时恢复完整曲线。

### 印刷安全（UV，600dpi，1mm = 23.64px）

**UV 打印机没有"半透明"这个概念**：渐隐/羽化过渡印出来是断阶、发白或直接印不出。所以图案边缘**只能靠实色形状**，不能靠 alpha 渐变：

- 图案最终 alpha **严格 0/1**（`np.unique(alpha)` 只能是 `[0., 1.]`）
- 想让图案"收得自然"→ 做成实色形状：宣纸撕边（低频 60–90px + 中频 20px + 高频 9px 三层起伏）、斜切、云纹缺口
- 曾用纵向 smoothstep 渐隐过渡，视觉上好看但**打不出来**，用户直接否掉
- 羽化只能留在 1px 以内做抗锯齿，任何超过几 px 的半透明带都要二值化

| 项目 | 极限 | 安全 | px |
|---|---|---|---|
| 线宽 | 0.15mm | ≥0.4mm | 3.5 / 9.5 |
| 最细字高 | 2.5mm | ≥3.5mm | 59 / 83 |
| 离壳边 | — | ≥1mm | 24 |

细线只做纯黑（四色套不准发虚）；金色只能 CMYK 仿土黄且必须实心；细线装饰类想法一律改成实心块。

### 自检与交付

- 导 **PNG**（带 alpha）看设计；导 JPG 会把透明压成黑底
- 看真实效果 → 合成到壳样机（`scripts/compose_mock.py`，`--protect` 改内联高斯羽化版本，硬矩形会在摄像头四周留方形亮块）
- 壳色三版对比（红/白/黑）按亮度重着色，用户喜欢一次看三色
- **套遮罩时先转 float**：`alpha * mask` 两个 uint8 相乘会溢出归零，整张图案消失、预览成了空壳。写法必须是 `a = np.array(im).astype(np.float32); a[:,:,3] = a[:,:,3] * m`
- **深色壳最能暴露描边问题**：原画自带的白色勾边在黑壳上会明显跳出来，红壳则与红布糊在一起。要判断"披风边缘自然不自然"，看黑壳最准

## ② 商品主图导出（毛笔字-新.psd）

### 标准四步（用户确认过的口径）

1. 打开 `毛笔字-新.psd`——**全程不关**
2. 打开 `公用图.psb` → 切一次图层可见性 → `save()`，触发智能对象重载
3. 改 `4炫酷黑主图` 的主标题（副标题仅在用户给定文字时改）
4. 逐组"只留本组可见"导出，落 `~/Desktop/<主标题>_<主体>/`

1/2/3 内部顺序可以互换（改标题放哪都行，只要在导出前），**唯一红线是别在导出前关掉 psd**。`export_main.sh` 已把 1–4 串成一条命令。

### 结构真相（踩过很多次）

- 顶层 22 个同级组：`1中国红主图`、`2古董白主图`、`3活力黄主图`、`4炫酷黑主图`、`午夜蓝主图`、`暗夜绿主图`、`5`–`12`（详情长图）、`13炫酷黑白底图`–`20橙色白底图`。**每组 = 一张商品图**
- `安全区参考`、`引用`、`勿动`、`抖音短视频封面设计` **永远隐藏**，不导出
- **每组下面挂着 20+ 套不同产品的文案组**（无所畏惧、无畏征途、911引擎、山海入梦、金葫捞福、流金天马…），只有**当前可见那一套**才是这个产品要的
- 组内还有 `主体`（壳样机 + `公用图` 图案层）；`主体/图层 537/538` 之类是旧版图案叠层

**推论**：改文案必须定位"组内当前可见的那个文案 LayerSet"，不能全局搜 `主标题`——否则会改到别的产品（实测改成了「致敬经典·911引擎」）。

### 智能对象：先开 psd，再保存 psb（顺序错就永远是旧图案）

壳面图案是**链接型智能对象**（层名形如 `公用图 拷贝`、`公用图白 拷贝 2`，`linked=true`，`fileReference=公用图.psb`）。PS 只在**源文档保存的那一刻**把新内容推给已经打开的宿主文档，所以：

```
✅ open 毛笔字-新.psd  →  open 公用图.psb  →  切一次图层可见性  →  save  →  回 psd 导出
❌ 先保存 psb 再开 psd          → 导出仍是旧图案（psd 读的是内嵌缓存）
❌ 先把 psd 关了再重开          → 同样回到旧缓存，之前刷新的都白干
```

- 判断有没有刷新成功：ActionManager 读 `smartObject` → `linkChanged`，true 表示磁盘已更新但 PS 还没重载，导出必是旧图
- 脚本更新命令**全部不可用**（2026-12 实测，全部报「该功能可能无法在这个版本中使用」）：`placedLayerEditContents`（非法参数）、`placedLayerUpdate`、`placedLayerUpdateAll`、`updateAllSmartObjects`、`updateSmartObject`、`smartObjectUpdate`、`Rplc`
- 所以**不要试图用脚本"更新智能对象"**，唯一的办法就是保存源文档
- 每批导出前先导 1 张看壳面，图案对了再跑全量——这条能省掉 22 张全部白导

### 各组文案可写性不一样（别想当然）

| 组 | 能不能改标题 |
|---|---|
| `4炫酷黑主图` | ✅ 唯一该改的组，`主标题` 下的文本层可直接写 |
| `1中国红主图` | ❌ 显示的大标题**不是**那个可写文本层；能写的是一个 b≈563,219–660,243 的小层，改了画面不动。要改只能手动或新建文本层 |
| `2古董白/3活力黄` | 没有产品主标题，只有卖点文字 |
| `午夜蓝/暗夜绿` | 有标题但模板自带坏字（如 `T山海urbo Cor`，原文 `Turbo Core` 被误改），不要照抄也不要擅自修 |
| `5`–`12`、`13`–`20` | 详情图 / 白底图，无标题 |

**默认只动 `4炫酷黑主图`**（用户明确要求）。看到别的组文案不对，报给用户，别自己上手改。

### 改什么

- 只改 **`4炫酷黑主图`** 当前可见文案组的 `主标题` 里那个文本层（名字形如 `时来运转`）
- 文本层是 `LayerKind.TEXT`；`主标题`/`副标题` 是它的父 LayerSet
- 内容格式 `"  " + 标题 + "\r"`（前面两个空格 + 末尾换行，跟原层一致）
- 副标题默认**不动**；用户点头给具体文字时才改（如「一身正气·护我周全」）
- 模板自身排版就是设计稿：4 字主标题 + 4字·4字 副标题。字数变了要按实测调字号

实测坐标参考（苹方 Semibold 48pt 主标题 / Regular 24pt 副标题）：
主标题占 `x 567–939`，副标题 `x 537–955`，右侧留白够。若设备上字体齐全，直接用模板原字号（14.53pt / 6.90pt）即可。

### 导出

```bash
scripts/export_main.sh "日照金山" "" "$HOME/Desktop/日照金山_雪山"
scripts/export_main.sh "日照金山" "" "$HOME/Desktop/日照金山_雪山" 1   # 只导 1 组，试跑用
```

脚本做的事：开 psd → **打开并保存 `公用图.psb` 刷新智能对象** → 关弹窗 → 改 4炫酷黑主图的可见文案组主标题 → 逐组"只留自己可见"→ `exportDocument(SAVEFORWEB, JPEG q92)` → 命名 `<主标题>_<序号>_<组名去前导数字>.jpg`（例 `义薄云天_01_中国红主图.jpg`）→ 关闭不保存 → 打日志。

**命名/落盘约定（用户定过）**：默认落地 `~/Desktop/<主标题>_<主体>/`，如 `义薄云天_关羽`；文件名带主标题前缀，22 张散在桌面也能认出来。**不要用副标题命名**（用户嫌「一身正气·护我周全」这类太长太软）。

副标题传 `""` 表示不动；传文字才会覆盖。四个参数：主标题 / 副标题或空 / 输出目录 / 可选只导前 N 组。

手工版 JSX 骨架：

```javascript
for(var j=0;j<order.length;j++){ var g=order[j];
  for(i=0;i<n;i++) d.layers[i].visible=(d.layers[i]==g);   // 一次只留一组
  d.exportDocument(new File(out.fsName+"/04_"+g.name+".jpg"), ExportType.SAVEFORWEB, o);
}
d.close(SaveOptions.DONOTSAVECHANGES);
```

### 导出坑

- **导出前先把智能对象刷新的顺序做对**（见上一节）：先开 psd 再存 psb。**别在导出前把文档关了再重开**——内存里的刷新状态会全部丢失，导出来是上一版图案（踩过多次，雪山/关羽来回串）
- `replaceContents` / ActionManager `Rplc` 在这台机器上**报「命令当前不可用」**，不能用来强刷智能对象
- 中文文件名在 ExtendJS 里是好的，但日志里会显示成 `%E4%B8%AD`，**不要为此改名**（`File.rename` 反而失败）
- 导出后落盘核对：`sips -g pixelWidth -g pixelHeight` 应为 1000×1000
- **输出目录**：`~/Desktop/...` 在沙箱 writable_roots 外，跑 `export_main.sh` 必须 `sandbox_permissions: require_escalated`。用户可能拒授权——被拒后不要换写法重试，直接提议改到项目目录（`/Users/baird/Doubao/chats/<会话>/` 内）导出，再让用户自己拖到桌面

## 目录约定

```
Desktop/mobile_case/            公用图.psb + 毛笔字-新.psd（母版）
Desktop/<主标题>_<主体>/         该产品的全套导出图（<主标题>_01_… ~ _22_…）
```

素材复制进 `ps-mcp/assets/` 再用，别在 Downloads 里直接改。

## 环境坑

- Python 要用 `.../workspace/.pyenv/bin/python`（有 pillow/numpy；系统 python3 可能没有）
- `timeout` 命令在 macOS 不存在
- 沙箱里跑 `node psc.mjs` 前必须 `cd ps-mcp && export HOME=$PWD/ps-home`
- AppleScript 默认 2 分钟就超时：长任务写 `osascript -e 'with timeout of 1500 seconds' -e '...' -e 'end timeout'`；Bash 工具本身上限 5 分钟，超过就 `run_in_background` + 轮询日志

## 讨论与迭代约定

- 图的内容风格不预设，构图和文案跟用户商量着定，允许反复改
- 一次只改一个变量（位置/字号/字体/文案），看完再改下一个
- 不擅自换文案语义、不擅自调色美化原图、不把合成图当实物确认

## 附录：字体自查

```bash
cd "$WORKSPACE/ps-mcp" && export HOME="$PWD/ps-home"
cat > /tmp/fontscan.jsx <<'EOF'
#target photoshop
(function(){
  var old=app.displayDialogs; app.displayDialogs=DialogModes.NO;
  var d=app.open(new File("/Users/baird/Desktop/mobile_case/毛笔字-新.psd")); app.activeDocument=d;
  var used={}, avail={};
  for(var i=0;i<app.fonts.length;i++) avail[app.fonts[i].postScriptName+""]=1;
  (function walk(s){ for(var k=0;k<s.layers.length;k++){ var L=s.layers[k];
    try{ if(L.kind==LayerKind.TEXT){ var fn=L.textItem.font+""; used[fn]=(used[fn]||0)+1; } }catch(e){}
    if(L.typename=="LayerSet") walk(L); } })(d);
  var o=[]; for(var k in used) o.push((avail[k]?"[OK] ":"[MISS] ")+k+" x"+used[k]);
  d.close(SaveOptions.DONOTSAVECHANGES); app.displayDialogs=old; return o.join("\n");
})();
EOF
osascript -e 'with timeout of 400 seconds' -e 'tell application "Adobe Photoshop 2025" to do javascript file POSIX file "/tmp/fontscan.jsx"' -e 'end timeout'
```

阿里官方 OSS 直链（`puhuiti.oss-cn-hangzhou.aliyuncs.com/AlibabaPuHuiTi-3.zip`）已 403，可用 npm 包取同一套 TTF：

```bash
npm pack @fontpkg/alibaba-pu-hui-ti-3-0 && tar xzf *.tgz && cp package/AlibabaPuHuiTi-3-*.ttf ~/Library/Fonts/
```

装完重启 Photoshop。

## 素材被画布截断时的「自然延伸」（实测通过）

原画右缘/下缘被截图截断，成图会出现一条竖直硬边，用户会描述为"断了"。先判断是**素材自带缺口**还是**被截断**：

- 素材自带的卷边镂空（红布被弧形纸色缺口切掉一角）→ 不要填，用 `R-G`（红的程度）决定 alpha 再二值化，边界自动沿红/纸过渡带走。
- 素材被截图边界截断（直线且延伸到画面外）→ 纯算法补不出来。已验证失败的做法：邻域扩散 inpaint、复制红布 patch、按列插值重绘、纯色平涂外扩（一定在接缝处出现竖直分界+拉丝）、逐行镜像（纹理对称、形状像气球）。

有效做法是「局部扩图 + 合成」：

1. 白底合成当前图案（透明处填 `(247,246,241)`），裁出**只含缺陷处**的小区域（如 416×570），放大 2×。
2. `FileBatchUpload` 上传拿 URL，`image_edit` 提示词必须点明「右侧是一条竖直硬边把布切断，右侧是空白背景，请把空白补成同一块布的自然延续」，并要求保持左侧内部褶皱不变、不加文字边框。**整图送进去会连人物一起重绘，只能送局部。**
3. 下回结果 `curl -O` 到本地，缩回原尺寸；如果延伸太长碰到壳边，把右段单独横向压缩（前 200 列 1:1，其余按比例压到目标宽度）。
   **贴回时坐标必须还原**，否则接缝错位（实测错 108px，出现一条白缝）：

   ```
   原坐标 = 生成图坐标 / 放大倍数 + 裁剪原点
   ```

   例：裁 `(540,120)-(714,680)` 放大 2×，生成图 548×1120；取 `x 348–548` 这段贴回原图，
   宽高要缩成 `100×560`，落点是 `(714, 120)`，不是 `(714, 0)`。
4. 背景判定：`norm(pixel-(247,246,241))>30` + `MedianFilter(5)` 去毛刺，二值化。
5. 合成时从布的内部开始替换（如 x≥1495 起 25px 线性过渡），只替换那条硬边右侧，左侧保留原稿，接缝落在布内部，肉眼无痕。
6. **接缝用数字验证，不要用眼睛**：贴完后逐列打印内容 y 范围，相邻列必须连续：

   ```python
   for x in (700,706,712,716,722,730,740,760):
       ys=np.where(a[:,x,3]>0)[0]; print(x,(ys.min(),ys.max()) if len(ys) else None)
   # 合格示例：712→(279,427)  716→(278,427)  722→(277,427)  740→(271,434)
   ```

   相邻列 y 范围跳变超过 12px 就是错位，缩略图上看不出来但打印会露。
6. **坑**：`rgb = arr[:,:,:3].astype(np.float32)` 是副本，改完必须 `np.dstack([rgb, A])` 重新组回，否则新像素 RGB 全 0（显示成黑块）。

### 先做四边自检，别只盯一处

素材可能**四边都被截断**（右缘披风、底边鞋底和刀尖都是），而且一处补完用户会看到下一处。开做前先跑一遍 ASCII 轮廓图定位所有"直线切口"：

```python
A = np.asarray(Image.open(p).convert("RGBA"))[:,:,3] > 0
for j in range(70):
    y0,y1 = int(j*H/70), int((j+1)*H/70)
    print(f"{y0:5d} " + "".join("#" if A[y0:y1,i*W//34:(i+1)*W//34].mean()>0.5 else "." for i in range(34)))
```

底边补全的做法与右缘相同，只需把输入图**下方留白 100–120px** 再送 `image_edit`，提示词写"下方空白区"，否则模型会以为底部本来就是完整轮廓。

- 生成图背景常是**米黄纸纹**而不是纯白：抠图判定用"四边中位色"`np.median(边缘像素)`，不要写死 `(247,246,241)`
- 补底后内容会超出画布：整体重排到 `top 1385 / bottom 3521`，`k = 2130 / 新内容高`（约 0.99，肉眼无感）；**宁可缩 0.5%，也不能让 top 越过 1380**
- 别用 `crop(bbox)` 再居中重排，那会让图案变窄、横向位置漂移；要么只 translate，要么按原图尺寸整幅重采样

## UV 打印工艺约束（用户口径，硬要求）

| 约束 | 数值 | 做法 |
|---|---|---|
| 无半透明 | alpha 只能 0/255 | 所有过渡靠"沿真实边界二值化"，不做渐隐 |
| 打印收缩 | 约 3px | 底部留 ≥7px、右缘留 ≥50px 余量；不再额外缩小主体，细节会丢 |
| 细笔画打不出 | — | 文字/印章笔画 ≥24px（@600dpi ≈ 1mm） |
| 镂空不可靠 | — | 印章、色块一律**实心**，字用深色**叠印**在实色上，不挖白字 |

补充执行细节：

- **缩边**：打印会整体内缩约 3px，图案的"有效边界"= 文件边界 −3px。所有内容离画布边至少 6px，底部留 7px、右缘留 50px+，用余量吃这次收缩，**不要靠放大主体去补偿**
- **半透明一律不过关**：不仅有渐隐问题，边缘 1px 抗锯齿也会被印成断阶。落盘前必须 `np.unique(alpha) == [0,255]`
- **最小笔画** ≥24px（600dpi ≈ 1mm）；细于这个的中文字直接改粗体或放大，别指望打印机能还原
- **最小色块**：实色块边长 ≥30px，小于这个的独立小点会印虚
- **套色**：同一层内相邻色差要够（ΔRGB ≥60），否则红底压暗红字这种组合在壳上会糊成一片
- **出血**：图案底部和右缘允许贴到出血位（bottom 3521 / right 1659），但**顶部 1380 是硬红线**，任何内容不得进入

印章做法（已定）：132×132 不透明红块 `#A82820`，字色 `#2E0A08` 宋体 2×2 排「汉寿亭侯」，落在人物右侧留白带 `(1462,2308)`。小于 5cm 的印 UV 缩 3px 就糊，朱文（红字白底）在浅色壳上完全没对比，别用。

## scripts

| 脚本 | 用途 |
|---|---|
| `export_main.sh` | 改黑色主图标题 + 22 组批量导出 |
| `cut_subject.py` | 切图（ridge 切天空 / subject 抠主体 / none 铺满） |
| `compose_mock.py` | 壳样机合成（按壳体明暗调制） |
| `ps.sh` | MCP 调用封装 |
