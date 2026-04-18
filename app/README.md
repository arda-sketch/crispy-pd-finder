# pii-scan

CLI utility for recursive PII scanning in mixed-format file storages.

## Quick start

```bash
cd app
python3 -m pip install -e .
PII_PASSPHRASE=dummy pii-scan scan --root ../ПДнDataset/share --out-dir ./out
```

Output: `out/result.csv`
