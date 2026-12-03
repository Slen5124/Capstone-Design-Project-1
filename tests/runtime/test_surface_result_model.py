import base64
import hashlib
import json
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))
from project_vision_models import VisionJobResult


def request_body():
    raw={'schema_version':'aloha-vision-service/1.0','roi_required':False}
    data=json.dumps(raw).encode()
    return {'claim_id':str(uuid4()),'status':'succeeded','input_fingerprint':'a'*64,
            'surface_result':{'raw_result':raw,'raw_result_sha256':hashlib.sha256(data).hexdigest(),
               'raw_result_bytes_base64':base64.b64encode(data).decode(),
               'selection_quality':{},'artifacts':[]}}


def test_surface_result_envelope_preserves_original_bytes_without_roi_schema():
    result=VisionJobResult.model_validate(request_body())
    assert result.result is None
    assert result.surface_result.raw_result['roi_required'] is False


def test_surface_result_model_rejects_modified_bytes_and_double_result():
    body=request_body()
    body['surface_result']['raw_result_bytes_base64']=base64.b64encode(b'{}').decode()
    with pytest.raises(ValidationError):
        VisionJobResult.model_validate(body)


def test_declared_image_artifact_cannot_be_silently_omitted():
    body=request_body()
    raw=body['surface_result']['raw_result']
    raw['artifacts']={'wall_surface_mask':{'filename':'wall_surface_mask.png'}}
    data=json.dumps(raw).encode()
    body['surface_result'].update(raw_result_sha256=hashlib.sha256(data).hexdigest(),
        raw_result_bytes_base64=base64.b64encode(data).decode())
    with pytest.raises(ValidationError):
        VisionJobResult.model_validate(body)
    body=request_body()
    body['status']='failed'
    body['error_code']='bad'
    with pytest.raises(ValidationError):
        VisionJobResult.model_validate(body)
