type Point = { x: number; y: number; oldX: number; oldY: number };

// Verlet integration with fixed endpoints and distance constraints.
export class ChainPhysics {
  private points: Point[] = [];

  update(ax: number, ay: number, bx: number, by: number, dt: number, maxLinks: number) {
    const distance = Math.hypot(bx - ax, by - ay);
    if (by <= ay + 1 || distance < 1) {
      this.points = [];
      return [];
    }
    const count = Math.min(maxLinks, Math.max(2, Math.ceil(distance / 7) + 1));
    if (this.points.length !== count + 1) {
      const previous = this.points;
      this.points = Array.from({ length: count + 1 }, (_, i) => {
        if (previous.length > 1) {
          const index = i * (previous.length - 1) / count;
          const a = previous[Math.floor(index)];
          const b = previous[Math.min(Math.floor(index) + 1, previous.length - 1)];
          const fraction = index % 1;
          const blend = (key: keyof Point) => a[key] + (b[key] - a[key]) * fraction;
          return { x: blend("x"), y: blend("y"), oldX: blend("oldX"), oldY: blend("oldY") };
        }
        const x = ax + (bx - ax) * i / count;
        const y = ay + (by - ay) * i / count;
        return { x, y, oldX: x, oldY: y };
      });
    }
    const points = this.points;
    const segment = Math.max(7, distance / count);
    const step = Math.min(dt, 0.032);
    for (let i = 1; i < count; i++) {
      const p = points[i];
      const x = p.x, y = p.y;
      p.x += (p.x - p.oldX) * 0.96;
      p.y += (p.y - p.oldY) * 0.96 + 950 * step * step;
      p.oldX = x;
      p.oldY = y;
    }
    points[0].x = ax; points[0].y = ay;
    points[count].x = bx; points[count].y = by;
    for (let iteration = 0; iteration < 8; iteration++) {
      for (let i = 0; i < count; i++) {
        const a = points[i], b = points[i + 1];
        const dx = b.x - a.x, dy = b.y - a.y;
        const length = Math.hypot(dx, dy) || 1;
        const correction = (length - segment) / length;
        const wa = i === 0 ? 0 : 1;
        const wb = i + 1 === count ? 0 : 1;
        if (!wa && !wb) continue;
        a.x += dx * correction * wa / (wa + wb);
        a.y += dy * correction * wa / (wa + wb);
        b.x -= dx * correction * wb / (wa + wb);
        b.y -= dy * correction * wb / (wa + wb);
      }
    }
    return points.slice(0, count).map((a, i) => {
      const b = points[i + 1];
      return {
        x: (a.x + b.x) / 2,
        y: (a.y + b.y) / 2,
        angle: -Math.atan2(b.x - a.x, b.y - a.y) * 180 / Math.PI,
      };
    });
  }
}
