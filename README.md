# PicForge · 本地批量图片格式转换器

面向 Windows 10 / 11 的桌面图片批量转换工具。支持 HEIC、HEIF、AVIF、WEBP、JXL、RAW、TIFF、BMP、SVG 等常见与新兴格式，批量输出为 JPG、PNG、WEBP 等主流格式。

**全部解码、缩放、压缩与写入都在本机完成，图片不会上传到任何服务器。**

![PicForge 主界面](docs/screenshot-main.png)

![转换结果与体积对比](docs/screenshot-result.png)

---

## 直接运行

从 [Releases](../../releases) 下载 `PicForge.exe` 双击运行，**无需安装 Python、Qt 或任何开发环境**。

- 支持系统：Windows 10（1809 及以上，64 位）/ Windows 11
- 首次启动约 3–8 秒：单文件 exe 会先把运行库解压到系统临时目录，之后启动更快
- 程序未做商业代码签名，首次运行若出现 “Windows 已保护你的电脑”，点击 **更多信息 → 仍要运行** 即可
- 个别杀毒软件可能对 PyInstaller 打包程序误报，可加入信任列表

---

## 功能一览

### 导入
- 文件批量导入、文件夹递归导入、直接拖拽文件 / 文件夹到窗口
- 自动识别格式，无需手动指定输入类型
- 支持同一批次混合多种输入格式
- 列表内实时读取分辨率与文件体积
- 支持移除选中、清空列表、双击打开原图

### 输出格式
- **JPG / JPEG**：通用照片格式，体积小
- **PNG**：无损，支持透明背景
- **WEBP**：高压缩，支持透明与无损
- **AVIF**：新一代高压缩格式，支持透明与无损
- **TIFF**：无损存档 / 印刷
- **BMP**：无压缩位图
- **JXL**：JPEG XL，兼顾画质与体积

### 质量与尺寸
- 质量滑块 1–100，可调压缩率与画质
- WebP / AVIF / JXL 支持**无损压缩**
- 保持原始尺寸
- 按百分比缩放
- 按长边像素缩放
- 指定宽度 / 指定高度（自动保持宽高比）
- 限制在指定边框内（不放大原图）
- Lanczos 高质量重采样，避免锯齿与模糊

### 画质一致性
- 自动读取 EXIF Orientation 并旋转像素，转换后不会出现“横竖颠倒”
- 保留 EXIF：相机型号、拍摄参数、时间等（JPG / PNG / WEBP / AVIF / TIFF）
- 色彩配置：保留原始 ICC / 转换为 sRGB / 移除
- 透明背景：保留 / 转白底 / 转黑底 / 自选颜色
- 自动处理 CMYK、16 位、调色板、灰度等特殊图像模式
- 输出采用“临时文件 + 原子替换”，转换失败不会留下损坏的半张图

### 批量命名与输出位置
- 保留原文件名
- 前缀 + 序号（可设起始序号与位数，如 `travel_001.jpg`）
- 自定义模板：`{name}`、`{index:03d}`、`{date}`、`{time}`、`{w}`、`{h}`、`{format}`
- 输出到原目录 / 指定文件夹 / 原目录下子文件夹
- 可保留导入时的文件夹层级
- 同名策略：自动追加序号 / 覆盖 / 跳过
- **任何情况下都不会覆盖正在转换的源文件**，同名时自动追加 `_converted` 或序号

### 进度与结果
- 实时进度条、当前处理数量、已用时间
- 完成 / 失败 / 跳过数量统计
- 每张图片转换前后体积与涨跌幅
- 整批总体积对比（如 `3.26 MB → 73.6 KB（-97.8%）`）
- 失败原因写入列表提示与“转换日志”
- 支持取消任务
- 自动记住上次使用的参数、窗口位置与输出目录

### 性能
- 解码与转换在后台线程执行，界面不卡顿
- 尺寸探测独立线程，批量导入时列表即时可用
- 单张顺序处理，降低高分辨率图片的峰值内存
- 实测可处理 7500 × 4000（3000 万像素）级别的图片
- 已验证 9 种输入格式混合批量转换

---

## 支持格式

### 输入

| 类型 | 扩展名 |
| --- | --- |
| HEIC / HEIF | `.heic` `.heif` `.hif` `.heics` `.heifs` |
| AVIF | `.avif` `.avifs` |
| WEBP | `.webp` |
| JPEG XL | `.jxl` |
| RAW | `.cr2` `.cr3` `.crw` `.nef` `.nrw` `.arw` `.sr2` `.srf` `.raf` `.rw2` `.orf` `.pef` `.srw` `.dng` `.3fr` `.fff` `.iiq` `.kdc` `.dcr` `.dcs` `.mrw` `.x3f` `.erf` `.raw` `.rwl` 等 |
| TIFF | `.tif` `.tiff` |
| BMP | `.bmp` `.dib` `.rle` |
| SVG | `.svg` `.svgz` |
| JPEG | `.jpg` `.jpeg` `.jpe` `.jfif` `.jif` `.jfi` |
| PNG | `.png` `.apng` |
| GIF | `.gif` |
| JPEG 2000 | `.jp2` `.j2k` `.jpx` `.jpf` `.jpm` |
| 其它 | `.tga` `.psd` `.ico` `.ppm` `.pgm` `.pbm` `.pnm` `.pcx` `.qoi` `.dds` `.hdr` |

### 输出

`JPG` · `PNG` · `WEBP` · `AVIF` · `TIFF` · `BMP` · `JXL`

---

## 使用步骤

1. 点击「添加图片 / 添加文件夹」，或把文件、文件夹直接拖进窗口
2. 在右侧选择输出格式、质量、尺寸、透明与元数据选项
3. 选择输出位置与命名规则
4. 点击「开始转换」
5. 转换完成后点击「打开输出目录」，或在列表里查看每张图的体积变化

---

## 格式与行为说明

- **动态图**：GIF / APNG / 动画 WebP / HEIC 连拍等只取第一帧。
- **多页 TIFF / PSD**：读取第一页 / 合成预览图。
- **SVG**：按目标尺寸进行矢量渲染，缩放不会损失清晰度；SVG 内的外部链接资源不会被加载。
- **RAW**：使用 LibRaw 解码为 sRGB 8-bit；RAW 内嵌的 EXIF 不会写入输出文件。
- **高位深 / HDR**：HEIC、AVIF、TIFF 等 10 位或 HDR 图像会统一转换为 8-bit SDR 输出（主流输出格式的限制）。
- **JXL**：当前编码插件不写入 EXIF，ICC 配置会保留。
- **透明输出**：PNG / WEBP / AVIF / TIFF / JXL 可保留 Alpha；JPG / BMP 不支持透明，会自动合成到所选背景色。
- **色彩配置**：BMP 不支持 ICC。选择「转换为 sRGB」时会嵌入标准 sRGB 配置；没有源配置的图片按 sRGB 处理。
- **EXIF 方向**：转换时会按 Orientation 旋转像素并移除该标签，避免看图软件二次旋转。
- **超大图**：受物理内存限制；处理数亿像素图片时建议分批进行。

---

## 自检与命令行（可选）

程序内置 25 项端到端自检，覆盖 HEIC / AVIF / JXL / TIFF / BMP / SVG 解码、EXIF 方向、ICC、透明、缩放、命名、16 位图、3000 万像素大图与全部输出编码：

```powershell
PicForge.exe --selftest D:\report
```

运行完成后会在 `D:\report\PicForge_selftest_时间戳\selftest_report.txt` 生成报告（窗口版无控制台输出，以报告和退出码为准）。

命令行批量转换：

```powershell
PicForge.exe --cli --format webp --quality 85 --resize long --long-edge 2048 --out D:\out D:\photos
```

常用参数：`--format`、`--quality`、`--lossless`、`--resize`、`--percent`、`--long-edge`、`--width`、`--height`、`--alpha`、`--no-exif`、`--icc`、`--prefix`、`--template`、`--start`、`--digits`、`--conflict`。

---

## 从源码构建

```powershell
python -m pip install -r requirements.txt
python make_icon.py
python -m PyInstaller --noconfirm --clean PicForge.spec
```

产物：`dist\PicForge.exe`（单文件，约 79 MB）。

开发环境：Python 3.13、PySide6 6.12、Pillow 13、pillow-heif 1.9、rawpy 0.28、pillow-jxl-plugin 1.3。

### 目录结构

```
PicForge/
├─ dist/PicForge.exe          最终可执行文件
├─ picforge/
│  ├─ formats.py              格式注册与识别
│  ├─ imageio.py              HEIC/AVIF/JXL/RAW/SVG/Pillow 解码
│  ├─ convert.py              缩放、透明、EXIF、ICC、命名、编码
│  ├─ tasks.py                尺寸探测与批量转换线程
│  ├─ model.py                图片列表数据模型
│  ├─ window.py               主界面
│  ├─ style.py                界面样式
│  ├─ cli.py                  命令行与自检
│  └─ main.py                 入口
├─ assets/                    图标与界面小图
├─ docs/                      界面截图
├─ make_icon.py               图标生成
├─ PicForge.spec              PyInstaller 配置
├─ version_info.txt           exe 版本信息
└─ build.ps1                  一键打包脚本
```

---

## 隐私说明

- 程序不包含任何网络请求、遥测或账号体系
- 图片只在本地内存与磁盘之间流转
- 转换日志仅保存在当前界面内，不自动上传
- 运行异常时会在 `%LOCALAPPDATA%\PicForge\error.log` 写入本地错误日志，便于排查

---

## 常见问题

**Q：第一次启动比较慢？**  
A：单文件 exe 需要解压运行库到临时目录，通常 3–8 秒；之后系统缓存会更快。

**Q：转出来的照片方向不对？**  
A：程序会读取 EXIF Orientation 并自动校正，同时移除该标签，主流看图软件不会再旋转。

**Q：转成 JPG 后透明背景变黑了？**  
A：JPG 不支持透明。请在「透明背景」里选择转白底、黑底或自定义颜色；JPG/BMP 会自动合成。

**Q：HEIC 无法导入？**  
A：程序已内置 libheif，不依赖 Windows 的 HEIF 扩展。若仍失败，请确认文件未损坏，或把该文件反馈用于排查。

**Q：为什么转换后文件反而变大了？**  
A：PNG/TIFF/BMP 属于无损或未压缩格式，体积通常大于有损压缩的 JPG/HEIC；体积变化列会以红色标出增大的文件。

**Q：会覆盖原图吗？**  
A：不会。即使选择“覆盖同名文件”，程序也会避开正在读取的源文件，必要时自动改名。

---

## 开源协议

[MIT](LICENSE)
