# Kitchen Intelligence Toolbox 离线版

这是可在无网络环境运行的厨房工作流工具。菜谱、推荐计算、海鲜计时和烹饪记录均在本机处理，不会向外部服务发送数据。

## 系统要求

- Windows 10/11、macOS 或常见 Linux 桌面系统
- Python 3.9 或更高版本
- 任意现代浏览器

无需安装 npm、FastAPI、数据库软件或其他 Python 包，首次启动也不需要联网。

## 启动

### macOS

双击 `start.command`。如果系统首次拦截，在“系统设置 → 隐私与安全性”中允许打开，或在终端运行：

```bash
./start.command
```

### Windows

双击 `start.bat`。

### Linux / 通用方式

```bash
python3 offline_server.py
```

启动后浏览器会自动打开 `http://127.0.0.1:8765`。保持启动窗口开启；结束时按 `Ctrl+C`。

若 8765 端口被占用，可使用：

```bash
python3 offline_server.py --port 0
```

## 数据与备份

首次启动会自动创建 `user-data/kitchen.db`。烹饪记录只保存在这个文件中。

- 备份：关闭程序后复制 `user-data/kitchen.db`。
- 恢复：关闭程序后，用备份文件替换它。
- 重置：关闭程序后删除 `user-data` 文件夹；下次启动会从内置菜谱库重新创建。

也可以通过环境变量 `KITCHEN_DATA_DIR` 把个人数据放到其他目录。

## 隐私和离线说明

- 运行期间只监听本机回环地址 `127.0.0.1`，局域网中的其他设备无法访问。
- 正常使用不读取任何 API 密钥，也不发起互联网请求。
- 包内 `manifest.json` 记录版本、数据量和每个文件的 SHA-256，可用于完整性核验。

## 故障排查

- 页面打不开：确认启动窗口仍在运行，并访问窗口显示的地址。
- 提示未找到 Python：安装 Python 3.9+；Windows 安装时启用 “Add Python to PATH”。
- 数据无法写入：把整个文件夹解压到有写权限的位置，例如“文档”，不要直接在压缩包预览中运行。
