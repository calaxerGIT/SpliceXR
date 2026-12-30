# Local problem report

Run `py -3 problem_report.py` from the checkout on the sender PC.
Review report.json and type yes to create splice-report.zip there.
Any other answer cancels. Existing archives are never overwritten.
The command has no upload step.

The report contains the sender build fingerprint, Python version,
remembered control, clipboard and sound answers, error category counts and up to ten
timing samples in milliseconds. Each log contributes at most its last
200 lines within 64 KiB. Missing logs give empty results. Free text,
screen identifiers, clock times, raw files and images are excluded.
