import Meta from 'gi://Meta';

const type = Meta.WindowType;
const protectedTypes = new Set([type.DIALOG, type.MODAL_DIALOG, type.MENU,
    type.DROPDOWN_MENU, type.POPUP_MENU, type.COMBO]);

// 只把当前工作区内的相交部分拷贝成数值。不把 Meta 对象、窗口身份或文字送进管道。
function clip(area, box) {
    const x = Math.max(area.x, box.x);
    const y = Math.max(area.y, box.y);
    const width = Math.min(area.x + area.width, box.x + box.width) - x;
    const height = Math.min(area.y + area.height, box.y + box.height) - y;
    return width > 0 && height > 0 ? {x, y, width, height} : null;
}

export function windowScene(shell, area) {
    const workspace = shell.workspace_manager.get_active_workspace();
    const focused = shell.display.focus_window;
    const protectedAreas = [];
    let focus = null;
    function protect(rect) {
        if (rect && !protectedAreas.some(r => r.x === rect.x && r.y === rect.y &&
            r.width === rect.width && r.height === rect.height))
            protectedAreas.push(rect);
    }

    // Shell 自己的菜单、模态遮罩不是应用窗口。抓取刚开始尚未分配尺寸时宁可先让开。
    if (shell.stage.is_grabbed) {
        const actor = shell.stage.get_grab_actor();
        if (!actor?.mapped)
            return {protectedAreas: [area]};
        const [x, y] = actor.get_transformed_position();
        const [width, height] = actor.get_transformed_size();
        if (!(width > 0 && height > 0))
            return {protectedAreas: [area]};
        protect(clip(area, {x, y, width, height}));
    }

    // 应用菜单也可能单独在 top_window_group 里。不要过滤所有 override-redirect。
    const actors = new Set([...shell.get_window_actors(), ...shell.top_window_group.get_children()]);
    for (const actor of actors) {
        const window = actor.meta_window;
        if (!actor.mapped || !window || window.minimized ||
            !window.located_on_workspace(workspace) || !window.showing_on_its_workspace())
            continue;
        const kind = window.get_window_type();
        const modal = protectedTypes.has(kind) || (kind === type.NORMAL && window.get_transient_for());
        if (modal) {
            protect(clip(area, window.get_frame_rect()));
            // 不截断最后几个弹窗。与 Simulation.MaxObstacles 一致，超限直接保护整屏。
            if (protectedAreas.length > 12)
                return {protectedAreas: [area]};
        } else if (window === focused) {
            focus = clip(area, window.get_frame_rect());
        }
    }
    return {protectedAreas, focus};
}

// 仅实际请求时取一个新点。身体上的事件和已接住的手势有各自的输入路径。
export function cursorPosition(shell, area, pet, holding) {
    if (!pet.reactive || !pet.mapped || !pet.opacity || pet.has_pointer || holding || shell.stage.is_grabbed)
        return null;
    const [{x, y}] = shell.backend.get_cursor_tracker().get_pointer();
    return x >= area.x && y >= area.y && x < area.x + area.width && y < area.y + area.height
        ? {x, y} : null;
}
