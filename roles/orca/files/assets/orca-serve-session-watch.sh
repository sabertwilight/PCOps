#!/bin/sh
# orca serve 会话门控 watcher（常驻 user 服务，orca-serve-session-watch.service）
#
# 每 3s 把 orca-serve 状态向目标状态收敛：存在活的 wayland socket（任意图形会话：
# 本地 Hyprland 或 RDP 登录的 GNOME）= serve 应运行；无会话 = serve 应停止。
#   有会话 + serve 未运行            → start（ExecStartPre 保证显示就绪）
#   有会话 + serve 活着但早于 socket → restart（显示换代：logout→login 后旧实例
#                                       还挂着死显示，不重挂就是无窗僵尸握单例锁）
#   无会话 + serve 活着              → stop（不给监护进程"内部重启成无窗实例"的
#                                       机会；stop 是干净停止，不触发 Restart）
#   其余（状态已对齐）               → no-op
#
# 为什么不用 .path unit：systemd 255 没有 PathChangedGlob（256+ 才有），而
# PathExistsGlob 盯的 $XDG_RUNTIME_DIR 是全会话最繁忙的目录（bus/pulse/dconf/
# swww socket 都在这），实测 60s 内连发 30 次触发把自己打成 failed。常驻轻量
# watcher 是 255 上唯一既安静又可靠的会话事件源；绝大多数迭代是 no-op，CPU 可忽略。
# agent/终端跑在独立的 daemon / terminal-host scope 里，serve 停了照跑。

set -u
runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

while :; do
    sock=""
    sock_ctime=0
    for s in "$runtime_dir"/wayland-*; do
        [ -S "$s" ] || continue
        c=$(stat -c %Z "$s" 2>/dev/null || echo 0)
        [ "$c" -ge "$sock_ctime" ] && sock="$s" && sock_ctime=$c
    done

    state=$(systemctl --user is-active orca-serve.service 2>/dev/null)

    if [ -n "$sock" ]; then
        if [ "$state" != "active" ]; then
            systemctl --user start orca-serve.service
        else
            serve_epoch=$(date -d "$(systemctl --user show orca-serve.service \
                -p ActiveEnterTimestamp --value 2>/dev/null)" +%s 2>/dev/null || echo 0)
            [ "$serve_epoch" -lt "$sock_ctime" ] && systemctl --user restart orca-serve.service
        fi
    else
        [ "$state" = "active" ] && systemctl --user stop orca-serve.service
    fi

    sleep 3
done
