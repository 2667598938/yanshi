import asyncio
import base64
import io
import json
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from app.errors import ApiError
from app.services import ai_capability_probe as probe


MODEL = 'synthetic/model'


def verify(capability, handler, *, provider='openai', version='', **options):
    connection = SimpleNamespace(provider_id=provider, endpoint='https://probe.invalid', api_key='synthetic-key')

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe.verify(client, connection, MODEL, version, capability, **options)

    return asyncio.run(run())


def chat(message, *, finish='stop', **fields):
    return httpx.Response(200, json={'model': MODEL, 'choices': [{'finish_reason': finish, 'message': message}],
                                     **fields})


def payload(request):
    assert request.method == 'POST'
    body = json.loads(request.content)
    assert body['model'] == MODEL
    return body


def code(body):
    prompt = body['messages'][0]['content']
    return prompt.rsplit(' ', 1)[-1]


@pytest.mark.parametrize('ending,expected_reason', [('done', None), ('eof', 'incomplete_stream'),
                                                     ('length', 'incomplete_stream'), ('wrong', 'response_mismatch')])
def test_stream_requires_completed_exact_challenge(ending, expected_reason):
    def handler(request):
        body = payload(request)
        assert body['stream'] is True
        assert request.headers['accept'] == 'text/event-stream'
        answer = ('incorrect' if ending == 'wrong' else code(body))
        chunks = [
            {'model': MODEL, 'choices': [{'delta': {'content': answer[:3]}}]},
            {'model': MODEL, 'choices': [{'delta': {'content': answer[3:]},
                                          'finish_reason': 'length' if ending == 'length' else 'stop'}]},
            {'model': MODEL, 'choices': [], 'usage': {'prompt_tokens': 14, 'completion_tokens': 6}},
        ]
        stream = ''.join(f'data: {json.dumps(chunk)}\n\n' for chunk in chunks)
        if ending != 'eof':
            stream += 'data: [DONE]\n\n'
        return httpx.Response(200, content=stream, headers={'content-type': 'text/event-stream'})

    result = verify('streaming', handler)
    assert result['status'] == ('failed' if expected_reason else 'verified')
    assert result['reason'] == expected_reason
    if expected_reason is None:
        assert (result['prompt_tokens'], result['completion_tokens']) == (14, 6)


@pytest.mark.parametrize('content', ['valid', 'wrong', 'extra', 'plain', 'duplicate'])
def test_structured_output_requires_one_exact_json_object(content):
    def handler(request):
        body = payload(request)
        schema = body['response_format']['json_schema']
        assert body['response_format']['type'] == 'json_schema'
        assert schema['strict'] is True
        assert schema['schema']['additionalProperties'] is False
        answer = code(body)
        values = {'valid': json.dumps({'code': answer}), 'wrong': json.dumps({'code': 'wrong'}),
                  'extra': json.dumps({'code': answer, 'comment': ''}), 'plain': answer,
                  'duplicate': '{"code":"wrong","code":' + json.dumps(answer) + '}'}
        return chat({'content': values[content]})

    result = verify('structured_output', handler)
    assert result['status'] == ('verified' if content == 'valid' else 'failed')


@pytest.mark.parametrize('variant', ['valid', 'wrong_name', 'wrong_code', 'wrong_type', 'repeat'])
def test_tool_probe_observes_one_function_call_without_execution(variant):
    requests = []

    def handler(request):
        body = payload(request)
        requests.append(request)
        assert len(body['messages']) == 1 and body['messages'][0]['role'] == 'user'
        assert body['tool_choice'] == {'type': 'function', 'function': {'name': 'record_probe'}}
        assert [t['function']['name'] for t in body['tools']] == ['record_probe']
        call = {'id': 'unexecuted', 'type': 'custom' if variant == 'wrong_type' else 'function',
                'function': {'name': 'other' if variant == 'wrong_name' else 'record_probe',
                             'arguments': json.dumps({'code': 'bad' if variant == 'wrong_code' else code(body)})}}
        return chat({'tool_calls': [call] * (2 if variant == 'repeat' else 1)}, finish='tool_calls')

    result = verify('tools', handler)
    assert len(requests) == 1
    assert result['status'] == ('verified' if variant == 'valid' else 'failed')


@pytest.mark.parametrize('provider', ['openai', 'claude'])
@pytest.mark.parametrize('capability', ['file', 'vision'])
def test_tiles_are_sent_only_as_real_media(provider, capability, monkeypatch):
    answer = 'green green green green green green'
    monkeypatch.setattr(probe, '_colored_tiles', lambda: (Image.new('RGB', (384, 96), 'green'), answer))

    def handler(request):
        body = payload(request)
        media, prompt = body['messages'][0]['content']
        assert answer not in prompt['text']
        if provider == 'claude':
            mime = media['source']['media_type']
            encoded = media['source']['data']
            assert media['type'] == ('document' if capability == 'file' else 'image')
            assert media['source']['type'] == 'base64'
        else:
            uri = media['file']['file_data'] if capability == 'file' else media['image_url']['url']
            header, encoded = uri.split(',', 1)
            mime = header.removeprefix('data:').removesuffix(';base64')
        content = base64.b64decode(encoded, validate=True)
        if capability == 'file':
            assert mime == 'application/pdf' and content.startswith(b'%PDF-') and b'%%EOF' in content[-20:]
            assert b'/Subtype /Image' in content
        else:
            assert mime == 'image/png'
            with Image.open(io.BytesIO(content)) as img:
                assert img.format == 'PNG' and img.size == (384, 96) and img.getpixel((0, 0)) == (0, 128, 0)
        if provider == 'claude':
            return httpx.Response(200, json={'model': MODEL, 'content': [{'type': 'text', 'text': answer}],
                                            'stop_reason': 'end_turn'})
        return chat({'content': answer})

    assert verify(capability, handler, provider=provider)['status'] == 'verified'


@pytest.mark.parametrize('version', ['revision-1', 'revision-2', None])
def test_pinned_response_requires_exact_version(version):
    def handler(request):
        metadata = {} if version is None else {'model_version': version}
        return chat({'content': code(payload(request))}, **metadata)

    result = verify('text', handler, version='revision-1')
    assert result['status'] == ('verified' if version == 'revision-1' else 'failed')
    if version != 'revision-1':
        assert result['reason'] == 'upstream_identity_mismatch'


@pytest.mark.parametrize('usage,expected', [(None, (None, None)), ({'prompt_tokens': 5}, (5, None)),
                                           ({'prompt_tokens': True, 'completion_tokens': 0}, (None, 0)),
                                           ({'prompt_tokens': 5, 'completion_tokens': 2}, (5, 2))])
def test_usage_requires_observed_positive_counts(usage, expected):
    def handler(request):
        return chat({'content': code(payload(request))}, usage=usage)

    result = verify('usage', handler)
    assert (result['prompt_tokens'], result['completion_tokens']) == expected
    if usage == {'prompt_tokens': 5, 'completion_tokens': 2}:
        assert result['status'] == 'verified'
    else:
        assert (result['status'], result['reason']) == ('inconclusive', 'unreported_usage')


@pytest.mark.parametrize('provider,capability,options', [('claude', 'tools', {}), ('deepseek', 'image', {}),
                                                         ('openai', 'video', {}),
                                                         ('openai', 'context_limit', {'context_limit': 8192})])
def test_unsupported_capability_blocks_before_transport(provider, capability, options):
    def handler(_):
        pytest.fail('unsupported capability reached the transport')

    with pytest.raises(ApiError) as exc:
        verify(capability, handler, provider=provider, **options)
    assert exc.value.status == 409
