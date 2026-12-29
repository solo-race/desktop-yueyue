import Meta from 'gi://Meta';

import {cursorPosition, windowScene} from '../gnome/scene.js';

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

const type = Meta.WindowType;
const area = {x: -1200, y: -150, width: 1200, height: 900};
const workspace = {};
const box = {x: -1250, y: 600, width: 1100, height: 300};
const actors = [];
const menus = [];
const stage = {is_grabbed: false};
let reads = 0, point;
const tracker = {get_pointer() {
    reads++;
    return [point, 0xff];
}};
const shell = {
    display: {}, stage,
    backend: {get_cursor_tracker: () => tracker},
    workspace_manager: {get_active_workspace: () => workspace},
    get_window_actors: () => actors,
    top_window_group: {get_children: () => menus},
};
function actor(kind, rect, extra = {}) {
    return {mapped: true, meta_window: {
        get_window_type: () => kind, get_frame_rect: () => rect,
        get_transient_for: () => null,
        located_on_workspace: w => w === workspace, showing_on_its_workspace: () => true,
        get title() { throw new Error('不能读标题'); },
        ...extra,
    }};
}
function scene() {
    return windowScene(shell, area);
}

const focus = actor(type.NORMAL, box);
shell.display.focus_window = focus.meta_window;
actors.push(focus, actor(type.NORMAL, area), {mapped: true}, actor(type.TOOLTIP, area),
    {...actor(type.MODAL_DIALOG, area), mapped: false}, actor(type.DIALOG, area, {minimized: true}),
    actor(type.MENU, area, {located_on_workspace: () => false}),
    actor(type.COMBO, area, {showing_on_its_workspace: () => false}),
    actor(type.POPUP_MENU, {...area, x: 0}));
const result = scene();
check(!result.protectedAreas.length &&
    JSON.stringify(result.focus) === '{"x":-1200,"y":600,"width":1050,"height":150}',
    '只保留可见、当前工作区相交的部分');

for (const kind of [type.DIALOG, type.MODAL_DIALOG, type.MENU, type.DROPDOWN_MENU, type.POPUP_MENU,
    type.COMBO, type.NORMAL]) {
    const popup = actor(kind, box, {get_transient_for: () => focus.meta_window});
    menus.push(popup);
    check(scene().protectedAreas.length === 1, '漏掉独立的弹窗');
    actors.push(popup, actor(type.DIALOG, box));
    check(scene().protectedAreas.length === 1, '相同区域不重复计数');
    actors.splice(-2);
    menus.pop();
}
stage.is_grabbed = true;
let grab = null;
stage.get_grab_actor = () => grab;
check(scene().protectedAreas[0] === area, '尚无抓取目标');
grab = {mapped: true, get_transformed_position: () => [-320, -180],
    get_transformed_size: () => [0, 0]};
check(scene().protectedAreas[0] === area, '尚未布局');
grab.get_transformed_size = () => [360, 90];
check(JSON.stringify(scene().protectedAreas) === '[{"x":-320,"y":-150,"width":320,"height":60}]',
    'Shell 菜单按变换后的坐标保护');
for (let i = 0; i < 11; i++)
    menus.push(actor(type.POPUP_MENU, {...box, y: box.y + i}));
check(scene().protectedAreas.length === 12, '应保留十二块区域');
menus.push(actor(type.DIALOG, {...box, x: -450}));
check(scene().protectedAreas.length === 1 && scene().protectedAreas[0] === area,
    '超限不能截断，整区让开');

const pet = {reactive: true, mapped: true, opacity: 255, has_pointer: false};
const sample = holding => cursorPosition(shell, area, pet, holding);
check(!sample(), '菜单抓取不采样');
stage.is_grabbed = false;
pet.mapped = false;
check(!sample(), '未显示不采样');
pet.mapped = true;
pet.opacity = 0;
check(!sample(), '遮挡不采样');
pet.opacity = 255;
check(!sample(true), '拖动不重复采样');
pet.reactive = false;
check(!sample(), '关闭不采样');
pet.reactive = pet.has_pointer = true;
check(!sample() && reads === 0, '身体命中不采样');
pet.has_pointer = false;
point = {x: -300.5, y: 713.25, z: 99};
check(JSON.stringify(sample()) === '{"x":-300.5,"y":713.25}', '只取当前坐标');
point = {x: -30, y: 750};
check(!sample() && reads === 2, '离开工作区不沿用上个点');
print('GNOME scene: focus, popups, workspace, grabs, overflow and cursor gating passed');
