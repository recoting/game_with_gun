@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo 正在请求管理员权限...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
powershell -NoProfile -Command "New-NetFirewallRule -DisplayName '枪手博弈 Web 8765' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -Profile Any | Out-Null"
if %errorlevel% equ 0 (
    echo 已放行 8765 端口，同一局域网的其他设备现在可以连接了。
) else (
    echo 添加失败，请手动在 Windows 防火墙放行 TCP 8765。
)
pause
