"""离线追踪既有品牌四块轮廓，运行时用贝塞尔曲线按设备像素绘制。"""
from collections import defaultdict
from PIL import Image


def simplify(points, tolerance=.75):
    if len(points) <= 2:
        return points
    ax, ay = points[0]
    bx, by = points[-1]
    length = ((bx-ax)**2 + (by-ay)**2)**.5 or 1
    distances = [abs((bx-ax)*(ay-y)-(ax-x)*(by-ay))/length for x, y in points]
    index = max(range(len(points)), key=distances.__getitem__)
    if distances[index] <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:index+1], tolerance)[:-1] + simplify(points[index:], tolerance)


def outline_logo(image):
    image = image.convert('RGBA')
    anchors = [(5, 43, 93), (1, 60, 150), (7, 110, 180), (27, 169, 224)]
    areas = [set() for _ in anchors]
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, alpha = image.getpixel((x, y))
            if alpha < 128:
                continue
            index = min(range(4), key=lambda i: sum((v-w)**2 for v, w in zip((r,g,b), anchors[i])))
            areas[index].add((x, y))
    paths = []
    for anchor, pixels in zip(anchors, areas):
        edges = defaultdict(list)
        for x, y in sorted(pixels):
            for neighbor, start, end in (
                ((x,y-1),(x,y),(x+1,y)), ((x+1,y),(x+1,y),(x+1,y+1)),
                ((x,y+1),(x+1,y+1),(x,y+1)), ((x-1,y),(x,y+1),(x,y))):
                if neighbor not in pixels:
                    edges[start].append(end)
        loops = []
        while edges:
            start = current = next(iter(edges))
            loop = [start]
            while True:
                following = edges[current].pop()
                if not edges[current]:
                    del edges[current]
                current = following
                if current == start:
                    break
                loop.append(current)
            loops.append(loop)
        loop = max(loops, key=len)
        split = max(range(len(loop)), key=lambda i: sum((a-b)**2 for a,b in zip(loop[i],loop[0])))
        points = simplify(loop[:split+1])[:-1] + simplify(loop[split:]+[loop[0]])[:-1]
        commands = [['M', *points[0]]]
        for i, p in enumerate(points):
            prev, nxt, end = points[i-1], points[(i+2)%len(points)], points[(i+1)%len(points)]
            commands.append(['C', round(p[0]+(end[0]-prev[0])/6,3), round(p[1]+(end[1]-prev[1])/6,3),
                             round(end[0]-(nxt[0]-p[0])/6,3), round(end[1]-(nxt[1]-p[1])/6,3), *end])
        commands.append(['Z'])
        paths.append({'color':'#%02X%02X%02X'%anchor, 'commands':commands})
    return {'format':'QPAINTER_LOGO_V1','width':image.width,'height':image.height,'paths':paths}
