# siliconie-local-disk

Keeps Siliconie's stored files in a folder on this server's own disk. Install it next to `siliconie-storage`;
storage finds it and keeps files with it.

```python
# settings.py
SILICONIE_LOCAL_DISK = {"root": BASE_DIR / "files"}
```

Only whoever runs the server chooses the folder; places cannot. Without it the provider is not ready. The bytes pass
through the platform on the way in and out, so it suits development, small installs and servers with a backed-up
disk; for more, use an object store such as `siliconie-s3-store`.
