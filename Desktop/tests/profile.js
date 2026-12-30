// profile.py 创建私有目录与软件渲染环境。只初始化后端，不启动窗口管理器或 Shell。
import Cairo from 'cairo';
import Cogl from 'gi://Cogl';
import Gio from 'gi://Gio';
import GioUnix from 'gi://GioUnix';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import System from 'system';

const [root, dir, loops, option] = ARGV;
const moduleAt = path => import(Gio.File.new_for_path(path).get_uri());
const context = Meta.create_context('YueyueProfile');
const Plugin = GObject.registerClass(class Plugin extends Meta.Plugin {});
context.set_plugin_gtype(Plugin.$gtype);
const [ok] = context.configure(['YueyueProfile', '--headless', '--wayland', '--no-x11']);
if (!ok || !context.setup() || !context.get_backend().is_headless() ||
    context.get_backend().is_rendering_hardware_accelerated())
    throw new Error('需要独立无屏软件渲染后端');

// 只计实际提交成功的 RGBA 字节；不是驱动内部流量。set_bytes 每次新建底层纹理。
let full = 0, sub = 0, rewrite = 0, bytes = 0;
const set = St.ImageContent.prototype.set_bytes;
const region = Cogl.Texture.prototype.set_region;
St.ImageContent.prototype.set_bytes = function (...args) {
    const done = set.apply(this, args);
    if (done) {
        full++;
        bytes += args[3] * args[4] * 4;
    }
    return done;
};
Cogl.Texture.prototype.set_region = function (...args) {
    const done = region.apply(this, args);
    if (done) {
        if (args[4] === this.get_width() && args[5] === this.get_height())
            rewrite++;
        else
            sub++;
        bytes += args[4] * args[5] * 4;
    }
    return done;
};

const ack = new Gio.DataInputStream({base_stream: new GioUnix.InputStream({fd: 0, close_fd: false})});
function sample(name, data) {
    print(JSON.stringify([name, data]));
    if (ack.read_line_utf8(null)[0] !== 'ok')
        throw new Error('测量进程中断');
}

const now = GLib.get_monotonic_time;

// 独立于预生成路线，用包内的真实管道发第一问。不扫描用户进程，也不运行 Shell。
async function startup({Renderer}, bind) {
    const {FramePipe} = await moduleAt(`${root}/pipe.js`);
    const {sprite, displaySprite} = bind(context.get_backend().get_stage());
    const body = sprite();
    sample('start');
    const start = now();
    const renderer = new Renderer(`${root}/sprites`);
    const atlas = now();
    let pipe;
    try {
        const [frame, prepared] = await new Promise((resolve, reject) => {
            pipe = new FramePipe(`${root}/bin/Desktop.dll`, (f, image) => resolve([f, image]), reject,
                {prepare: f => renderer.prepareAsync(f)});
            pipe.tick({x: -1280.25, y: -53.25, width: 1280, height: 720});
        });
        // 旧管道只交付回帧，由显示端取图；新管道会等到素材就绪。
        const image = renderer.prepareAsync ? prepared : renderer.prepare(frame);
        displaySprite(body, image);
        const total = now() - start;
        if (frame.step !== 0 || image.chair || image.desk || full !== 1)
            throw new Error('首帧不是正面单张身体');
        sample('startup', [pipe._process.get_identifier(), atlas - start, total, bytes]);
    } finally {
        renderer.cancel?.();
        await pipe?.close();
        body.destroy();
    }
}

async function measure({Renderer, WIDTH, HEIGHT, paintBehind, paintFront}, bind) {
    const {sprite, displaySprite} = bind(context.get_backend().get_stage());
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH, HEIGHT);
    const cr = new Cairo.Context(surface);
    const chair = sprite(), body = sprite(), desk = sprite();
    sample('start');
    const start = now();
    const renderer = new Renderer(`${root}/sprites`);
    sample('atlas', now() - start);

    // 侧头的一拍可能解两次（步态与头片）。逐帧累计，异步等块和 JSON 等仍算在 prepare 内。
    let decode;
    for (const blocks of [renderer.atlas.blocks, renderer.atlas.reactions.blocks]) {
        if (!blocks)
            continue;
        const read = blocks.read.bind(blocks);
        blocks.read = pose => {
            const t = now();
            const value = read(pose);
            decode = (decode ?? 0) + (now() - t);
            return value;
        };
    }

    let last, first = true, due = 0;
    for (let i = 0; i < loops; i++) {
        const stream = Gio.File.new_for_path(`${dir}/trace`).read(null);
        const frames = new Gio.DataInputStream({base_stream: stream});
        const batch = [];
        let current;
        for (;;) {
            const [line] = frames.read_line_utf8(null);
            const split = line?.indexOf(' ');
            const name = line?.slice(0, split);
            if (current && current !== name)
                sample('end', [i, current, batch.splice(0)]);
            if (line === null)
                break;
            current = name;
            full = sub = rewrite = bytes = 0;
            decode = null;
            const delay = due - now();
            if (delay > 0)
                await new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, Math.ceil(delay / 1000), () => {
                    resolve();
                    return GLib.SOURCE_REMOVE;
                }));
            const a = now();
            if (option === 'paced')
                due = a + 33000;
            const frame = JSON.parse(line.slice(split + 1));
            const image = renderer.prepareAsync ? await renderer.prepareAsync(frame) : renderer.prepare(frame);
            const b = now();
            const props = image.remains ?? image;
            const previous = last?.remains ?? last;
            const dx = props.left - image.left, dy = props.top - image.top;
            displaySprite(chair, props.chair, previous?.chair, dx, dy);
            const before = bytes;
            displaySprite(body, image, last);
            const bodyBytes = bytes - before;
            displaySprite(desk, props.desk?.layer, previous?.desk?.layer, dx, dy);
            last = image;
            const c = now();
            cr.setOperator(Cairo.Operator.CLEAR);
            cr.paint();
            cr.setOperator(Cairo.Operator.OVER);
            paintBehind(cr, frame, image);
            paintFront(cr, frame, image);
            batch.push([now() - a, b - a, c - b, full, rewrite, sub, bytes, bodyBytes, decode]);
            if (batch.length === 120 || first) {
                sample('batch', [i, name, batch.splice(0)]);
                first = false;
            }
        }
        frames.close(null);
        sample('lap', i);
    }
    renderer.cancel?.();
    System.gc();
    sample('gc');
    cr.$dispose();
    surface.finish();
    for (const actor of [chair, body, desk])
        actor.destroy();
}
async function check({Renderer}, bind) {
    const {verify} = await import('./textures.js');
    const original = await moduleAt(`${option}/render.js`);
    await verify(bind(context.get_backend().get_stage()),
        new original.Renderer(`${option}/sprites`), new Renderer(`${root}/sprites`), `${dir}/trace`);
}
// GJS 1.88 直接用模块顶层 await 等计时器，即使是空回调也会忙等。
// 与宿主一样让 GLib 主循环调度计时器和 GIO；循环退出后再传递原始错误。
async function run() {
    const render = await moduleAt(`${root}/render.js`);
    const {bind} = await moduleAt(`${dir}/host.js`);
    const task = loops === 'verify' ? check : loops === 'startup' ? startup : measure;
    return task(render, bind);
}
const loop = GLib.MainLoop.new(null, false);
const quit = () => loop.quit();
let result;
GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
    result = run();
    result.then(quit, quit);
    return GLib.SOURCE_REMOVE;
});
loop.run();
await result;
System.gc();
