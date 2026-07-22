# Your private domains live here

Files in this folder (except this README) are **gitignored** and never pushed.

Put your real `DomainConfig` here — the one that knows your project's field
names, prompts, and extraction rules — then run with:

```bash
export JOSEPDFS_DOMAIN=domains_local.mine   # Windows: set JOSEPDFS_DOMAIN=...
python cli.py path/to/document.pdf
```

Start by copying `domains/example.py` here and adapting it. Nothing in this
folder is part of the public repository.
