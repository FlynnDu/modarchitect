# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 16:05
# @Author  : Codex
# @File    : env.py
"""使用外部显式连接和研究库元数据运行 Alembic。"""

from alembic import context

from modarchitect.persistence.schema import metadata
from modarchitect.runtime import store as runtime_store
from modarchitect.persistence import source_store
from modarchitect.persistence import dataset_store
from modarchitect.persistence import report_store
from modarchitect.persistence import design_save_store
from modarchitect.persistence import collection_task_store
from modarchitect.persistence import collection_archive_store
from modarchitect.persistence import register_collection_archives
from modarchitect.persistence import batch_implementation_store
from modarchitect.persistence import training_scope_store
from modarchitect.persistence import shared_collection_tables
from modarchitect.persistence import overview_store, summary_store
from modarchitect.persistence import asset_sync_store


def migrate() -> None:
    """在传入的 PostgreSQL 连接上运行迁移或元数据比较。"""
    connection = context.config.attributes["connection"]
    assert runtime_store.runs.metadata is metadata
    assert source_store.snapshots.metadata is metadata
    assert dataset_store.datasets.metadata is metadata
    assert report_store.tasks.metadata is metadata
    assert design_save_store.saves.metadata is metadata
    assert collection_task_store.plans.metadata is metadata
    assert all(table.metadata is metadata for table in collection_archive_store.archive_tables().values())
    assert register_collection_archives.registrations.metadata is metadata
    assert batch_implementation_store.batches.metadata is metadata
    assert training_scope_store.scopes.metadata is metadata
    assert all(table.metadata is metadata for table in shared_collection_tables.TABLES)
    assert summary_store.dataset_summaries.metadata is metadata
    assert summary_store.run_summaries.metadata is metadata
    assert overview_store.current.metadata is metadata
    assert asset_sync_store.asset_observations.metadata is metadata
    assert asset_sync_store.delivery_outbox.metadata is metadata
    context.configure(connection=connection, target_metadata=metadata, include_schemas=True,
                      include_name=lambda name, kind, parents: kind != "schema" or name in (None, "dataset"))
    with context.begin_transaction():
        context.run_migrations()


migrate()
