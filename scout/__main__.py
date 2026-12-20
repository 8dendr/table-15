"""Scout command line. Defaults to a simulated, persistent table."""
import argparse
import asyncio
import contextlib
import json
import fcntl
from pathlib import Path
import sys

from .controller import Scout
from .mock import DEMO, Table
from .store import Memory


async def demo(bot):
    async def request(text):
        print("> " + text)
        print(bot.submit(text))
        await asyncio.wait_for(bot.idle.wait(), 10)
        if bot.latched or bot.message.startswith("Paused"):
            raise RuntimeError(bot.status())
    await request("arrange")
    print("> get me the blue pen")
    bot.submit("get me the blue pen")
    async with asyncio.timeout(5):
        while bot.robot.state["held"] != "blue":
            await asyncio.sleep(.005)
    await request("get me the red one instead")
    assert bot.db.get("out") == "red"
    await request("return")
    await request("arrange")


async def console(bot, voice):
    loop = asyncio.get_running_loop()
    inputs = asyncio.Queue()
    def read():
        line = sys.stdin.readline()
        if not line:
            loop.remove_reader(sys.stdin)
        inputs.put_nowait(line)
    loop.add_reader(sys.stdin, read)
    listener = None
    if voice:
        async def speak():
            try:
                from .voice import listen
                await listen(bot.submit, bot.status, bot.colors, epoch=lambda: bot.version)
            except Exception as e:
                print("Voice unavailable:", type(e).__name__, "— use keyboard.")
        listener = asyncio.create_task(speak())
    print("arrange | get blue | get red instead | return | status | scan | teach | arm | stop | reset | quit")
    try:
        while True:
            line = await inputs.get()
            if not line or line.strip() == "quit":
                break
            if line.strip() == "confirm-lift" and bot.robot.real:
                print(bot.robot.confirm_lift())
            else:
                print(bot.submit(line.strip()))
    finally:
        if not bot.idle.is_set():
            bot.stop()
        loop.remove_reader(sys.stdin)
        if listener:
            listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listener


async def main():
    cli = argparse.ArgumentParser()
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="scripted, isolated simulation")
    mode.add_argument("--station", type=Path, help="supervised hardware station JSON")
    cli.add_argument("--voice", action="store_true")
    args = cli.parse_args()
    if args.demo and args.voice:
        cli.error("use --voice by itself for the interactive table")
    config = json.loads(args.station.read_text()) if args.station else DEMO
    folder = Path("data")
    folder.mkdir(exist_ok=True)
    if not args.demo:
        lock = (folder / ("station.lock" if args.station else "simulation.lock")).open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            cli.error("Another controller is running here. Use only one Scout process.")
    db = Memory(":memory:" if args.demo else folder / ("station.db" if args.station else "simulation.db"))
    if args.station:
        from .setup import validate
        robot = validate(config)
        # Never silently transplant a learned layout or pending transfer to another station.
        if db.get("station") not in (None, config):
            cli.error("Station changed. Reconcile with operator and archive old data/station.db first.")
        db.save("setup", config["setup"], station=config)
        await robot.start()
        print("HARDWARE · read only until manually armed")
    else:
        print("SIMULATION · no physical robot")
        robot = Table(db, .06 if args.demo else .65)
    bot = Scout(robot, db, config)
    if bot.latched:
        print("STOP latched. Inspect the station. Reconcile interrupted work before reset.")
    worker = asyncio.create_task(bot.run())
    try:
        print(bot.submit("scan"))
        await bot.idle.wait()
        if args.demo:
            await demo(bot)
        else:
            await console(bot, args.voice)
    finally:
        if not bot.idle.is_set():
            if not bot.latched:
                bot.stop()
            await bot.idle.wait()
        if bot.stopping:
            await bot.stopping
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
        await robot.close()
        db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
