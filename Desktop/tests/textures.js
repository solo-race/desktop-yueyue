// 仅由 profile.py --verify 在私有软件后端调用；不把审片、回读或 GC 算进性能。
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import System from 'system';

const data = pixels => pixels instanceof Uint8Array ? pixels : pixels.get_data();

// 绘制参数和拾取带也须逐帧一致。模型锚点由 atlas.js 全量核对，像素另查实际上传。
function motion({index, face, portrait, angle, left, top, boxes, tailX, tailY, rootShift, rootDrop, spell, desk, remains}) {
    const effect = s => s && [s.cue, s.amount, s.x, s.y, s.scale, s.edge, s.motes];
    return JSON.stringify([index, face, portrait, angle, left, top, boxes, tailX, tailY, rootShift, rootDrop,
        effect(spell), spell?.tip, spell?.contact, effect(desk), desk?.item, desk?.cover, desk?.crown,
        remains && [remains.left, remains.top, effect(remains.spell), effect(remains.desk)]]);
}

// St 的图标接口按正方形读回。在同样的透明扩边上比较完整上传与原位替换，
// 让两条路都经过实际的纹理存储、预乘和回读转换，不把 PNG 编码当作原始 RGBA。
function readback(context, before, width, height, region, expected) {
    const side = Math.max(width, height);
    const texture = St.ImageContent.new_with_preferred_size(side, side);
    const read = (pixels, patch) => {
        const square = new Uint8Array(side * side * 4);
        for (let y = 0; y < height; y++)
            square.set(pixels.subarray(y * width * 4, (y + 1) * width * 4), y * side * 4);
        if (!texture.set_bytes(context, square, Cogl.PixelFormat.RGBA_8888, side, side, side * 4))
            throw new Error('完整样本上传失败');
        if (patch) {
            if (!texture.get_texture().set_region(...patch))
                throw new Error('局部样本上传失败');
            texture.invalidate();
        }
        const [stream] = texture.load(side, null);
        const result = GdkPixbuf.Pixbuf.new_from_stream(stream, null).read_pixel_bytes();
        stream.close(null);
        return result;
    };
    if (!read(before, region).equal(read(data(expected))))
        throw new Error('纹理回读不一致');
}

// 与计时分开。申请字节含可能取消的预读，装入字节含重复访问，都不是物理磁盘流量。
function watchBlocks(...streams) {
    let issued = 0, requested = 0, used = 0, loaded = 0;
    const seen = new Set();
    for (const blocks of streams) {
        const request = blocks._request.bind(blocks);
        const use = blocks._use.bind(blocks);
        const read = blocks.read.bind(blocks);
        blocks._request = block => {
            issued++;
            requested += block.length * 4;
            request(block);
        };
        blocks._use = (block, bytes) => {
            seen.add(block);
            used++;
            loaded += bytes.length;
            use(block, bytes);
        };
        blocks.read = pose => {
            if (blocks._records.get(pose).block !== blocks._block)
                throw new Error('宿主解码时退回了离线同步读取');
            return read(pose);
        };
    }
    return () => print(`${issued} block requests (${requested} B), ${used} consumed (${loaded} B), ${seen.size} distinct`);
}

// 测量轨迹不混入人为跳帧。只在纹理验收的末尾重放四个实拍，强制让
// 同一底图从头片直跳袖片再回来；两片既不包含彼此也不共用左上角。
function* frames(stream) {
    let smile, wave, blink;
    for (;;) {
        const [line] = stream.read_line_utf8(null);
        if (!line)
            break;
        const frame = JSON.parse(line.slice(line.indexOf(' ') + 1));
        const {gesture, rest} = frame.pose;
        if (gesture.cue === 'SoftSmile' && gesture.amount === 1)
            smile = frame;
        if (rest.clip === 'Wave' && rest.frame === 48)
            wave = frame;
        if (rest.clip === 'Wave' && frame.pose.blink >= .8)
            blink = frame;
        yield frame;
    }
    if (!wave || !smile || !blink)
        throw new Error('没有取得浅笑、挥手和挥手中眨眼的实际帧');
    yield* [smile, wave, smile, blink];
}

export async function verify({sprite, displaySprite}, original, current, trace) {
    const slots = ['chair', 'body', 'desk'].map(name => ({name, actor: sprite(), updates: 0, rewrites: 0}));
    let active, context, report, count = 0, samples = 0, portraits = 0, restored = 0;
    let sleeves = 0, switched = 0;
    const isWave = image => current.atlas.reactions.clips.Wave.includes(image.portrait);
    const full = St.ImageContent.prototype.set_bytes;
    const region = Cogl.Texture.prototype.set_region;
    St.ImageContent.prototype.set_bytes = function (...args) {
        if (active) {
            context = args[0];
            active.bytes = data(args[1]).slice();
        }
        return full.apply(this, args);
    };
    Cogl.Texture.prototype.set_region = function (...args) {
        if (active)
            active.region = args;
        return region.apply(this, args);
    };

    const stream = new Gio.DataInputStream({base_stream: Gio.File.new_for_path(trace).read(null)});
    const bodies = current.atlas.blocks, patches = current.atlas.reactions.blocks;
    let interrupted = false;
    const layers = image => {
        const props = image.remains ?? image;
        return [props.chair, image, props.desk?.layer];
    };
    for (const frame of frames(stream)) {
        if (count === 0) {
            // 在首块异步完成之前暂停，再原地恢复：不能装入或投递那次旧请求。
            const canceled = current.prepareAsync(frame);
            current.cancel();
            if (await canceled !== null)
                throw new Error('未丢弃暂停前的旧请求');
            report = watchBlocks(bodies, patches);
        }
        if (!interrupted && frame.pose.gesture.cue === 'Glance' && frame.pose.gesture.amount > .1) {
            // 先取消首次真实侧头的异步读取，再从同一拍恢复，不能交付半张图。
            const canceled = current.prepareAsync(frame);
            if (!patches._pending)
                throw new Error('侧头时未立即读取头部');
            current.cancel();
            if (await canceled !== null || bodies._pending || patches._pending)
                throw new Error('暂停没有同时撤销步态和侧头读取');
            interrupted = true;
        }
        const before = original.prepare(frame);
        const after = await current.prepareAsync(frame);
        if (motion(before) !== motion(after))
            throw new Error(`动作、拾取或特效参数不符：${count}`);
        const reference = layers(before);
        for (const [i, image] of layers(after).entries()) {
            const slot = slots[i];
            const {actor, last} = slot;
            const expected = reference[i];
            if (!!image !== !!expected)
                throw new Error(`图层可见性不符：${count} ${slot.name}`);
            const texture = actor.get_content()?.get_texture();
            active = slot;
            displaySprite(actor, image, last);
            active = null;
            slot.last = image;
            if (!image)
                continue;
            if (slot.region) {
                if (actor.get_content().get_texture() !== texture)
                    throw new Error('局部上传更换了底图');
                const [u, v, x, y, w, h, sw, sh, format, stride, patch] = slot.region;
                if (u || v || w !== sw || h !== sh || stride !== w * 4 ||
                    format !== Cogl.PixelFormat.RGBA_8888 || patch.length !== h * stride)
                    throw new Error('局部上传参数不符');
                const whole = w === image.width && h === image.height;
                let sample = (whole ? ++slot.rewrites : ++slot.updates) <= 12;
                if (image.surface?.base === last.surface?.base &&
                    (image.portrait != null || last.portrait != null)) {
                    const arm = isWave(image) || isWave(last);
                    const jump = image.portrait !== null && last.portrait !== null && isWave(image) !== isWave(last);
                    const [width, height] = jump ? [272, 360] : arm ? [256, 274] :
                        [208, image.index === 0 ? 240 : 260];
                    if (whole || w !== width || h !== height)
                        throw new Error(`换片未按新旧裁幅并集上传：${count} / ${w}×${h}`);
                    sample = jump ? ++switched <= 3 : arm ? ++sleeves <= 8 :
                        image.portrait != null ? ++portraits <= 8 : ++restored <= 5;
                }
                if (sample) {
                    readback(context, slot.bytes, image.width, image.height, slot.region, expected.pixels);
                    samples++;
                }
                for (let row = 0; row < h; row++)
                    slot.bytes.set(patch.subarray(row * stride, (row + 1) * stride),
                        ((y + row) * image.width + x) * 4);
                slot.region = null;
            }
            // 连未重新上传的帧也核对：检查连续眨眼、平视复原、换桌、抓走再放回。
            if (['width', 'height', 'x', 'y', 'sx', 'sy', 'angle', 'opacity'].some(k => image[k] !== expected[k]) ||
                !GLib.Bytes.new(slot.bytes).equal(expected.pixels))
                throw new Error(`纹理与原版不符：${count} ${slot.name}`);
        }
        if (++count % 60 === 0)
            System.gc();
    }
    stream.close(null);
    current.cancel();
    St.ImageContent.prototype.set_bytes = full;
    Cogl.Texture.prototype.set_region = region;
    for (const slot of slots)
        slot.actor.destroy();
    if (!portraits || !restored || !sleeves || !interrupted || switched < 3 ||
        slots[1].updates <= portraits + restored + sleeves + switched ||
        !slots[2].updates || slots.some(slot => !slot.rewrites))
        throw new Error('未覆盖眼睛、头部、挥手、回正、换片、桌前局部上传或同尺寸纹理复用');
    report();
    print(`${count - 4} frames + 4 jumps, ${slots[1].updates} local (${portraits} head, ${restored} restore, ` +
        `${sleeves} sleeve, ${switched} head/sleeve), ` +
        `${slots[2].updates} contact updates, ` +
        `${slots.map(slot => slot.rewrites).join('/')} rewrites, ${samples} native readbacks match`);
}
