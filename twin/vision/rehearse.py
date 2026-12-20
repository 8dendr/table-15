"""Replay fictional D435 landmarks in memory. No device access or registration files."""

from pathlib import Path

from calibrate import fit, read

EXAMPLE = Path(__file__).with_name("observations.synthetic.json")


def rehearse(data):
    if data.get("source") != "synthetic" or data.get("captured_unix_nano") != 0:
        raise ValueError(
            "rehearsal requires synthetic observations with timestamp zero"
        )
    result = fit(data)
    # Deliberately omit the transforms. Only report how well this simulation fits.
    return {key: result[key] for key in ("source", "fit", "holdout")}


if __name__ == "__main__":
    report = rehearse(read(EXAMPLE))
    print(
        "SYNTHETIC D435 rehearsal only. No hardware calibration or registration saved."
    )
    for split in ("fit", "holdout"):
        stats = report[split]
        print(
            f"{split} ({stats['count']} targets)  "
            f"RMS {stats['rms_mm']:.3f} mm / {stats['rms_px']:.3f} px  "
            f"max {stats['max_mm']:.3f} mm / {stats['max_px']:.3f} px"
        )
