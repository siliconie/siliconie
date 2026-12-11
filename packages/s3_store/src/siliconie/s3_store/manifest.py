"""S3 storage's manifest: one storage provider, keeping files in an S3-compatible bucket a place may choose."""
from siliconie.kernel import CONTAINER, Bool, Manifest, SecretRef, Settings, Text

from . import __version__
from .infrastructure.s3 import S3Store

settings = Settings("s3_store", [
    Text("endpoint", default="", scope=CONTAINER, max_length=300,
         label="The store's address, such as https://s3.eu-west-1.amazonaws.com or "
               "https://<account>.r2.cloudflarestorage.com"),
    Text("region", default="us-east-1", scope=CONTAINER, max_length=60,
         label="The bucket's region, such as eu-west-1; auto for Cloudflare R2"),
    Text("bucket", default="", scope=CONTAINER, max_length=100, label="The bucket files are kept in"),
    Text("access_key", default="", scope=CONTAINER, max_length=200, label="The access key id"),
    SecretRef("secret_key", default="secret://s3_store/secret_key", scope=CONTAINER,
              label="The secret holding the secret access key"),
    Bool("path_style", default=True, scope=CONTAINER,
         label="Address the bucket in the path (https://host/bucket/key), as MinIO and most stores accept"),
])

manifest = Manifest(
    name="s3_store",
    summary="Keeps stored files in an S3-compatible bucket: AWS S3, Cloudflare R2, MinIO, Wasabi and others.",
    tier="integration",
    categories=["content.files"],
    tags=["s3", "object-storage"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "storage": ">=0.1,<0.2"},
    settings=settings,
    plugins=[S3Store],
)
