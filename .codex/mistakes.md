# 已知错误与避免重复排查

| 症状 | 根因/背景 | 首选处理 |
| --- | --- | --- |
| `WinError 10106` 或“无法加载或初始化请求的服务提供程序” | Windows Winsock/本地代理链路不可用 | 先检查系统代理监听端口；必要时重启系统或执行管理员 `netsh winsock reset` 后重启；不要先修改业务代码。 |
| `127.0.0.1:7898` 代理连接失败 | 系统代理启用但本地 Clash/Mihomo 端口未监听 | 用 `curl --proxy http://127.0.0.1:7898 -I https://pypi.org` 验证；确认内核/端口后再装依赖。 |
| 项目 `venv` 指向 Windows Store 已失效 Python | 原 Python 3.13 安装路径丢失 | 使用项目当前 Python 3.12 环境；不要删除备份环境。 |
| MinerU Windows `mineru.exe` 报路径规范化错误 | pip 生成的启动器兼容性问题 | 使用 Python 入口 `from mineru.cli.client import main; main()`；代码已内置该回退。 |
| 数学 OCR 与 PDF 文本不一致 | 文本层与图像层独立、公式可能被拆块 | 保留截图和候选；使用双路径识别，不能静默覆盖。 |
| `WH` 被解析为无序符号 | 矩阵相乘中符号出现顺序有语义 | 保留公式顺序；不得对参与维度检查的符号排序。 |

