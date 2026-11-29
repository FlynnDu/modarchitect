# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 19:02
# @Author  : Codex
# @File    : test_dispatch_capacity.py
"""真实数据库和公开领取协议核对混合任务容量、并发认领及终态释放。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from test_input_acquisition import SOURCE_INTERNAL, source_plan, source_request
from test_research_runtime import BASE, INTERNAL, WORKER, WRITE, ScientificRunner
from test_research_runtime import runtime_clients as runtime_clients
from modarchitect.runtime.executor import execute


def sources(client, count):
    """创建真实封存的气象采集队列，不直接写调度表。"""
    saved = client.post(BASE+'/plans', headers={**WRITE,'Idempotency-Key':str(uuid4())}, json={'definition':source_plan()})
    assert saved.status_code == 200, saved.text
    result = []
    for _ in range(count):
        response = client.post(BASE+'/plans/'+saved.json()['design_id']+'/input-acquisitions',
                               headers={**WRITE,'Idempotency-Key':str(uuid4())}, json=source_request())
        assert response.status_code == 202, response.text
        result.append(response.json()['acquisition_id'])
    return result


def finish(client, job):
    """从已领取投递的准确输入计算并回传，终态必须释放持久占位。"""
    response = client.post(INTERNAL+'/claim',headers=WORKER,json={'run_id':job['run_id'],'dispatch_token':job['dispatch_token']})
    assert response.status_code == 200, response.text
    claim = response.json()
    result = execute(claim['input'],ScientificRunner())
    completed = client.post(INTERNAL+'/runs/'+job['run_id']+'/complete',headers=WORKER,json={'attempt_id':claim['attempt_id'],'result':result})
    assert completed.status_code == 200 and completed.json()['status'] == 'succeeded', completed.text


@pytest.mark.usefixtures('legacy_field_directory')
def test_parallel_source_dispatch_waits_for_capacity_and_cancel_releases(runtime_clients):
    """多个分发器并发时只能领取两个，其余仍queued；取消释放而非丢任务。"""
    client, _ = runtime_clients
    identities = sources(client,3)
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = list(pool.map(lambda _: client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job'],range(6)))
        selected = [job['acquisition_id'] for job in jobs if job]
        assert len(selected) == len(set(selected)) == 2
        [waiting] = set(identities)-set(selected)
        assert client.get(BASE+'/input-acquisitions/'+waiting).json()['status'] == 'queued'
        result = client.post(SOURCE_INTERNAL+'/'+selected[0]+'/dispatch',headers=WORKER,json={'scheduler_id':None,'error':'transport result unknown'})
        assert result.status_code == 200
        assert client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job'] is None
        assert client.post(BASE+'/input-acquisitions/'+selected[0]+'/cancel',headers=WRITE).json()['status'] == 'cancelled'
        assert client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job']['acquisition_id'] == waiting
        assert client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job'] is None
    finally:
        for identity in identities:
            client.post(BASE+'/input-acquisitions/'+identity+'/cancel',headers=WRITE)


@pytest.mark.usefixtures('legacy_field_directory')
def test_source_and_training_share_capacity_and_completion_releases(runtime_clients):
    """来源与训练共用两个执行槽，不各自领取两个后挤入同一Worker。"""
    client, _ = runtime_clients
    identities = sources(client,2)
    example = client.get(BASE+'/examples/multivariable').json()
    saved = client.post(BASE+'/plans',headers={**WRITE,'Idempotency-Key':str(uuid4())},json={'definition':example['definition'],'observations':example['observations'],'data_kind':'synthetic'}).json()
    run = client.post(BASE+'/runs',headers={**WRITE,'Idempotency-Key':str(uuid4())},json={'design_id':saved['design_id'],'expected_revision':saved['revision'],'observations':example['observations'],'data_kind':'synthetic'})
    assert run.status_code == 200, run.text
    try:
        source = client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job']
        training = client.post(INTERNAL+'/dispatch/next',headers=WORKER).json()['job']
        assert source and training
        assert client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job'] is None
        finish(client,training)
        next_source = client.post(SOURCE_INTERNAL+'/dispatch/next',headers=WORKER).json()['job']
        assert next_source and next_source['acquisition_id'] != source['acquisition_id']
    finally:
        for identity in identities:
            client.post(BASE+'/input-acquisitions/'+identity+'/cancel',headers=WRITE)
