import Clutter from 'gi://Clutter';

// 弹窗挡住时整组隐去，但保留映射和已按下的手。与暂停时真正 hide() 不同，
// 这时不能让 notify::mapped 把尚未送达的松手改成 Cancel。
export function setCovered(actor, covered) {
    const opacity = covered ? 0 : 255;
    if (actor.opacity !== opacity) {
        actor.opacity = opacity;
        actor.queue_relayout();
    }
}

// 命中只决定能否开始抓取。按下后不再用身体范围判断是否松手，也不申请模态抓取。
export function connectPointer(actor, stage, tracker, input) {
    let hand = null;
    let buttons = 0, pending = 0;
    function detach() {
        if (buttons)
            stage.disconnect(buttons);
        if (pending)
            stage.disconnect(pending);
        buttons = pending = 0;
    }
    function cancel(clearHover = false) {
        if (hand || clearHover)
            input('Cancel', 0, 0);
        hand = null;
        if (!actor.has_pointer)
            detach();
    }
    function release(x, y) {
        hand = null;
        input('Up', x, y);
        if (!actor.has_pointer) {
            detach();
            input('Leave', 0, 0);
        }
    }
    function move(x, y) {
        if (hand) {
            if (hand[0] === x && hand[1] === y)
                return;
            hand = [x, y];
        }
        input('Move', x, y);
    }
    function button(_, event) {
        if (!actor.reactive || !actor.mapped || stage.is_grabbed ||
            event.get_button() !== Clutter.BUTTON_PRIMARY)
            return Clutter.EVENT_PROPAGATE;
        if (event.type() === Clutter.EventType.BUTTON_PRESS) {
            // 两次采样之间若丢了松手，上一抓只能结束在最后确认的位置。
            if (hand)
                release(...hand);
            // 按原始按下点检查拾取栈，排除透明、被挡住和先离开才按下的情况。
            const point = event.get_coords();
            if (!actor.opacity || stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, ...point) !== actor)
                return Clutter.EVENT_PROPAGATE;
            hand = point;
            input('Down', ...point);
            return Clutter.EVENT_STOP;
        }
        if (hand && event.type() === Clutter.EventType.BUTTON_RELEASE) {
            release(...event.get_coords());
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }

    // 仅命中本体时监听按钮。Mutter 可能先派发离开，再把同一帧的按下发给新目标；
    // 也可能把下一次按下交给上次的隐式捕获者。因此用捕获阶段，并等这帧结束再解绑。
    actor.connect('notify::has-pointer', () => {
        if (actor.has_pointer) {
            if (!buttons)
                buttons = stage.connect('captured-event::button', button);
        } else if (!pending) {
            pending = stage.connect('after-update', () => {
                if (actor.has_pointer) {
                    stage.disconnect(pending);
                    pending = 0;
                } else if (hand) {
                    // 跨窗时尽早收下被截走的松手，别把下一次窗口拖动接到上一抓。
                    syncPointer();
                } else {
                    detach();
                }
            });
        }
    });
    actor.connect('motion-event', (_, event) => {
        if (actor.reactive) {
            if (hand && !(event.get_state() & Clutter.ModifierType.BUTTON1_MASK))
                cancel();
            move(...event.get_coords());
        }
        return Clutter.EVENT_PROPAGATE;
    });
    // 交叉事件不携带按键状态，快速出界和身体追上指针都不是松手。
    actor.connect('enter-event', (_, event) => {
        if (!hand && actor.reactive)
            move(...event.get_coords());
        return Clutter.EVENT_PROPAGATE;
    });
    actor.connect('leave-event', () => {
        if (!hand && actor.reactive)
            input('Leave', 0, 0);
        return Clutter.EVENT_PROPAGATE;
    });
    actor.connect('notify::reactive', () => {
        if (!actor.reactive)
            cancel(true);
        // 仅重绘可能沿用下层窗口的命中区域，重新布局让静止指针也能重新命中。
        actor.queue_relayout();
    });
    actor.connect('notify::mapped', () => {
        if (!actor.mapped)
            cancel();
    });
    const grab = stage.connect('notify::is-grabbed', () => {
        if (stage.is_grabbed)
            cancel();
    });
    actor.connect('destroy', () => {
        cancel();
        detach();
        stage.disconnect(grab);
    });

    // 原生 Wayland 窗口可能在 Clutter 派发前截走移动和松手。
    // 仅在已命中的抓取中核对位置和左键；合成器跳帧时仍在发往模拟前核对。
    function syncPointer() {
        if (!hand)
            return false;
        const [point, state] = tracker.get_pointer();
        if (state & Clutter.ModifierType.BUTTON1_MASK)
            move(point.x, point.y);
        else
            release(point.x, point.y);
        return !!hand;
    }
    return syncPointer;
}
