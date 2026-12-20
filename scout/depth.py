"""Optional read-only depth diagnostic. No robot, network, recordings or RGB."""

import argparse
import math
from statistics import median, quantiles

WIDTH, HEIGHT = 640, 480


def check_regions(bench, lid, size):
    if size % 2 == 0 or not 5 <= size <= 49:
        raise ValueError("Use an odd patch width between 5 and 49 pixels.")
    r = size // 2
    for x, y in (bench, lid):
        if not (r <= x < WIDTH - r and r <= y < HEIGHT - r):
            raise ValueError("A patch falls outside the raw 640x480 depth image.")
    if max(abs(b - l) for b, l in zip(bench, lid)) < size:
        raise ValueError("Choose two non-overlapping patches.")


def sample(frame, center, size):
    """Median depth in mm for a small, single-surface patch."""
    cx, cy = center
    r = size // 2
    values = []
    for y in range(cy - r, cy + r + 1):
        for x in range(cx - r, cx + r + 1):
            z = frame.get_distance(x, y) * 1000
            if math.isfinite(z) and z > 0:
                values.append(z)
    if len(values) < 0.8 * size * size:
        raise ValueError("Too many missing depth values. Choose another flat patch.")
    deciles = quantiles(values, n=10, method="inclusive")
    if deciles[-1] - deciles[0] > 12:
        raise ValueError("Noisy or mixed depths. Move the patch away from edges.")
    return median(values)


def measure(pipeline, bench, lid, size):
    check_regions(bench, lid, size)
    table, top = [], []
    previous = -1
    for i in range(25):
        frame = pipeline.wait_for_frames(2000).get_depth_frame()
        if not frame or frame.get_frame_number() <= previous:
            raise ValueError("Missing or repeated depth frame.")
        previous = frame.get_frame_number()
        if i >= 10:  # discard warmup frames
            table.append(sample(frame, bench, size))
            top.append(sample(frame, lid, size))
    if any(max(series) - min(series) > 8 for series in (table, top)):
        raise ValueError("Scene or depth readings unstable. Recheck the fixed camera.")
    delta = [a - b for a, b in zip(table, top)]
    return median(table), median(top), median(delta), max(delta) - min(delta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("--bench", "--lid"):
        parser.add_argument(
            option,
            required=True,
            type=int,
            nargs=2,
            metavar=("U", "V"),
            help="Patch centre in raw depth pixels",
        )
    parser.add_argument("--size", type=int, default=11, help="Odd patch width in pixels")
    parser.add_argument("--serial", help="Select a specific RealSense if several are connected")
    args = parser.parse_args()
    try:
        check_regions(args.bench, args.lid, args.size)
        import pyrealsense2 as rs

        pipe = rs.pipeline()
        config = rs.config()
        if args.serial:
            config.enable_device(args.serial)
        config.enable_stream(rs.stream.depth, WIDTH, HEIGHT, rs.format.z16, 30)
        pipe.start(config)
        try:
            bench, lid, delta, spread = measure(pipe, args.bench, args.lid, args.size)
        finally:
            pipe.stop()
    except ImportError:
        parser.error("Install the optional pyrealsense2 binding. See docs/depth.md.")
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))
    print(f"Median depth in mm   bench {bench:.1f}   lid {lid:.1f}")
    print(f"Bench minus lid along sensor Z   {delta:.1f} mm   observed range width {spread:.1f} mm")
    print("Operator diagnostic only. Check actual height and clearance independently.")


if __name__ == "__main__":
    main()
