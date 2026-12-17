import argparse
import logging
import sys

from agent.utils import check_ffmpeg, setup_logging, load_config, ensure_dirs
from agent import pipeline as pl

ensure_dirs()
cfg = load_config()
log = setup_logging(cfg)


def main():
    check_ffmpeg()
    from agent.utils import check_imagemagick
    check_imagemagick()
    parser = argparse.ArgumentParser(description="YouTube Shorts Auto-Creator Agent")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("run-once")
    sub.add_parser("schedule")
    sub.add_parser("auth")
    sub.add_parser("dry-run")
    args = parser.parse_args()

    if args.cmd == "auth":
        from agent.uploader import auth_only
        auth_only()
        return
    if args.cmd == "dry-run":
        path, meta = pl.run_pipeline(upload=False, dry_run=True)
        print("VIDEO:", path)
        return
    if args.cmd == "run-once":
        path, meta = pl.run_pipeline(upload=True, dry_run=False)
        print("VIDEO:", path)
        return
    if args.cmd == "schedule":
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
        import pytz
        tz = pytz.timezone(cfg["schedule"]["timezone"])
        sched = BlockingScheduler(timezone=tz)
        times = cfg["schedule"]["times"]
        def job():
            try:
                pl.run_pipeline(upload=True, dry_run=False)
            except Exception as e:
                log.exception("Scheduled run failed: %s", e)
        for t in times:
            h, m = t.split(":")
            sched.add_job(job, CronTrigger(hour=int(h), minute=int(m), timezone=tz))
            log.info("Scheduled daily at %s %s", t, cfg["schedule"]["timezone"])
        log.info("Scheduler started. Press Ctrl+C to stop.")
        sched.start()
        return
    parser.print_help()


if __name__ == "__main__":
    main()
