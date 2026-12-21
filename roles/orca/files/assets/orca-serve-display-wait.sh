#!/bin/sh
# orca serve 拉 UI 前的显示等待（orca-serve.service ExecStartPre 调用，$1=预算秒数）
#
# 设计决策（2026-12-18）：放弃"开机自活"，serve 生命周期完全跟随图形会话
# （见 orca-serve-session-watch.path 联动起停）。本脚本只负责兜住"wayland socket
# 已出现但 manager env 尚未 import 变量"的竞态：现场发现 socket 并 set-environment
# 补齐（ExecStart 是独立进程，只认 manager env）。超时 fail 交给 systemd 重试，
# 绝不 fallback 到 Xvfb——UI 抢在可用显示之前起来会变成无窗实例且握死单例锁，
# 点桌面图标只转发给它，表现为"打不开"（2026-12-17/18 两次实测，logout→login
# 与开机早于登录两条路径同病根）。

set -u

budget="${1:-180}"
runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

have_display() {
    # env 已有值且对应 socket 存在
    [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$runtime_dir/$WAYLAND_DISPLAY" ] && return 0
    # env 缺值：runtime dir 下现场发现活 socket
    for sock in "$runtime_dir"/wayland-*; do
        [ -S "$sock" ] || continue
        WAYLAND_DISPLAY=${sock##*/}
        export WAYLAND_DISPLAY
        if [ -z "${DISPLAY:-}" ]; then
            # XWayland socket（RDP GNOME 会话可能是 :1024 等，不硬编码 :0）
            for x in /tmp/.X11-unix/X*; do
                [ -S "$x" ] || continue
                DISPLAY=":${x##*/X}"
                break
            done
        fi
        systemctl --user set-environment \
            "WAYLAND_DISPLAY=$WAYLAND_DISPLAY" "DISPLAY=${DISPLAY:-:0}"
        return 0
    done
    return 1
}

i=0
while ! have_display; do
    # 无会话：fail 交给 systemd Restart=on-failure 重试，不进 headless
    [ "$i" -ge "$budget" ] && exit 1
    sleep 1
    i=$((i + 1))
done

# 就绪后停 2s：compositor 刚起时 import/输入法等尚未落定（2026-12-17 实测）
sleep 2
