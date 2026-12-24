import Cairo from 'cairo';

// 调用方已把画布原点移到桌面原点。尾巴在衣裙后面，所有点都是桌面坐标。
export function drawTail(cr, {pose: {tail}}, rootShift, rootDrop) {
    const nodes = [tail.root];
    for (let i = 1; i < 16; i++)
        nodes.push(tail[`p${i}`]);
    nodes.push(tail.heart);
    // 把起坐投影和贴地时的偏差分摊到关节，保持末节切线和心尖朝向，不动模拟回帧。
    if (rootShift || rootDrop) {
        for (let i = 0; i < 15; i++) {
            const t = 1 - i / 15;
            const weight = t * t * (3 - 2 * t);
            const {x, y} = nodes[i];
            nodes[i] = {x: x + rootShift * weight, y: y + rootDrop * weight};
        }
    }

    cr.save();
    cr.setLineCap(Cairo.LineCap.ROUND);
    for (let i = 0; i < 16; i++) {
        const a = nodes[Math.max(0, i - 1)];
        const b = nodes[i];
        const c = nodes[i + 1];
        const d = nodes[Math.min(16, i + 2)];
        // 相邻段共享关节切线。圆端搭接，沿尾根到尾尖收细、由炭灰渐黑。
        const t = i / 15;
        const shade = .12 * (1 - t);
        cr.setSourceRGB(shade, shade, shade);
        cr.setLineWidth(4.26 - 1.86 * t);
        cr.moveTo(b.x, b.y);
        cr.curveTo(b.x + (c.x - a.x) / 6, b.y + (c.y - a.y) / 6,
            c.x - (d.x - b.x) / 6, c.y - (d.y - b.y) / 6, c.x, c.y);
        cr.stroke();
    }

    // 末节从心形凹口接入，尖端沿最后一节的方向伸出。
    const {heart, p15} = tail;
    cr.translate(heart.x, heart.y);
    cr.rotate(Math.atan2(heart.y - p15.y, heart.x - p15.x) - Math.PI / 2);
    cr.moveTo(0, 0);
    cr.curveTo(-3.6, -6.5, -8, -5.4, -8, 0);
    cr.curveTo(-8, 4.3, -3.2, 7.8, 0, 11.25);
    cr.curveTo(3.2, 7.8, 8, 4.3, 8, 0);
    cr.curveTo(8, -5.4, 3.6, -6.5, 0, 0);
    cr.fill();
    cr.restore();
}
