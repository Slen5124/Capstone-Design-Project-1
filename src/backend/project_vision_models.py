"""Vision intake request/response models, isolated from the live API's public models."""
import base64
import binascii
import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from project_models import Input


class DailyRecordIntake(Input):
    """Register one site-scoped photo candidate without accepting client ROI data."""
    id: UUID
    location_id: UUID
    photo_file_id: UUID
    captured_at: datetime
    schedule_id: UUID
    view_key: str = Field(min_length=1, max_length=128)
    mapping_version: str = Field(min_length=1, max_length=64)

    @model_validator(mode='after')
    def valid(self):
        if self.captured_at.utcoffset() is None:
            raise ValueError('촬영 시각에 시간대가 필요합니다.')
        return self


class VisionClaim(Input):
    id: UUID
    worker_id: str = Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9._-]+$')


class VisionTargetResult(Input):
    target_key: str = Field(min_length=1, max_length=128)
    roi_px: Annotated[int, Field(strict=True, ge=1, le=25_000_000)]
    installed_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)]
    not_installed_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)]
    occluded_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)]
    not_target_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)]
    other_surface_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)] = 0
    invalid_px: Annotated[int, Field(strict=True, ge=0, le=25_000_000)] = 0
    # The CPU adapter emits these derived hints. The API recomputes and persists
    # them from the pixel counts in accept_result; they are never trusted.
    observed_fraction: Annotated[float, Field(strict=True, ge=0, le=1)] | None = None
    installed_ratio: Annotated[float, Field(strict=True, ge=0, le=1)] | None = None
    mean_confidence: Annotated[float, Field(strict=True, ge=0, le=1)]
    sharpness_score: Annotated[float, Field(strict=True, ge=0, le=1_000_000_000)] | None = None
    mean_luma: Annotated[float, Field(strict=True, ge=0, le=255)] | None = None
    extreme_luma_fraction: Annotated[float, Field(strict=True, ge=0, le=1)] | None = None
    review_required: bool | None = None

    @model_validator(mode='after')
    def pixels_match_roi(self):
        if (self.installed_px + self.not_installed_px + self.occluded_px + self.not_target_px +
                self.other_surface_px + self.invalid_px != self.roi_px):
            raise ValueError('분류 픽셀 합계가 ROI 픽셀 수와 일치해야 합니다.')
        return self


class VisionResultArtifact(Input):
    schema_version: Literal['vision-result-v1', 'vision-result-v2']
    candidate_id: UUID
    source_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    model_fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    roi_fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    quality_policy_version: str = Field(min_length=1, max_length=64)
    targets: list[VisionTargetResult] = Field(max_length=100)

    @model_validator(mode='after')
    def unique_targets(self):
        keys = [item.target_key for item in self.targets]
        if len(keys) != len(set(keys)):
            raise ValueError('결과의 target_key는 중복될 수 없습니다.')
        if self.schema_version == 'vision-result-v2':
            required = {'other_surface_px', 'invalid_px', 'sharpness_score', 'mean_luma',
                        'extreme_luma_fraction', 'review_required'}
            if any(not required.issubset(item.model_fields_set) for item in self.targets):
                raise ValueError('v2 결과에는 6분할 픽셀과 사진 품질 지표가 필요합니다.')
            if any(item.sharpness_score is None or item.mean_luma is None or
                   item.extreme_luma_fraction is None or item.review_required is None
                   for item in self.targets):
                raise ValueError('v2 결과의 사진 품질 지표는 null일 수 없습니다.')
        return self


class VisionRuntimeArtifact(Input):
    artifact_key: str = Field(pattern=r'^[a-z][a-z0-9_]{0,63}$')
    filename: str = Field(pattern=r'^[a-z][a-z0-9_]*\.(?:png|jpg)$')
    size_bytes: int = Field(strict=True, ge=1, le=10 * 1024 * 1024)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    bytes_base64: str = Field(max_length=13_981_016)


class VisionSurfaceArtifact(Input):
    raw_result: dict
    raw_result_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    raw_result_bytes_base64: str = Field(max_length=2_796_204)
    selection_quality: dict
    artifacts: list[VisionRuntimeArtifact] = Field(default_factory=list, max_length=16)

    @model_validator(mode='after')
    def original_bytes_match(self):
        try:
            data = base64.b64decode(self.raw_result_bytes_base64, validate=True)
            if len(data) > 2 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != self.raw_result_sha256:
                raise ValueError('Raw result size or SHA mismatch')
            def invalid_number(value):
                raise ValueError('Non-finite JSON number')
            parsed = json.loads(data.decode('utf-8'), parse_constant=invalid_number)
            if (parsed != self.raw_result or parsed.get('schema_version') != 'aloha-vision-service/1.0'
                    or parsed.get('roi_required') is not False):
                raise ValueError('Raw service result differs from original bytes or schema')
            if sum(record.size_bytes for record in self.artifacts) > 20 * 1024 * 1024:
                raise ValueError('Runtime artifact total exceeds 20MiB')
            seen = set()
            for record in self.artifacts:
                if record.artifact_key in seen:
                    raise ValueError('Duplicate runtime artifact')
                seen.add(record.artifact_key)
                original = parsed.get('artifacts', {}).get(record.artifact_key)
                if not isinstance(original, dict) or original.get('filename') != record.filename:
                    raise ValueError('Artifact not declared by raw service result')
                content = base64.b64decode(record.bytes_base64, validate=True)
                if len(content) != record.size_bytes or hashlib.sha256(content).hexdigest() != record.sha256:
                    raise ValueError('Runtime artifact bytes or SHA mismatch')
            expected = {key for key, item in parsed.get('artifacts', {}).items()
                        if isinstance(item, dict) and isinstance(item.get('filename'), str)
                        and item['filename'].lower().endswith(('.png', '.jpg', '.jpeg'))}
            if seen != expected:
                raise ValueError('All declared runtime image artifacts must be supplied')
        except (binascii.Error, UnicodeError, TypeError, AttributeError) as exc:
            raise ValueError('Invalid raw service result bytes') from exc
        return self


class VisionJobResult(Input):
    claim_id: UUID
    status: Literal['succeeded', 'failed']
    input_fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    result: VisionResultArtifact | None = None
    surface_result: VisionSurfaceArtifact | None = None
    error_code: str | None = Field(default=None, min_length=1, max_length=128,
                                   pattern=r'^[A-Za-z0-9._-]+$')

    @model_validator(mode='after')
    def match_result_state(self):
        if self.status == 'succeeded' and (
                (self.result is None) == (self.surface_result is None) or self.error_code is not None):
            raise ValueError('성공 결과 본문을 보내고 error_code는 생략하세요.')
        if self.status == 'failed' and (self.result is not None or self.surface_result is not None
                                        or self.error_code is None):
            raise ValueError('실패에는 결과 본문 없이 error_code가 필요합니다.')
        return self


class DailyFinalize(Input):
    id: UUID
    expected_selection_version: Annotated[int, Field(strict=True, ge=0)]
    candidates_digest: str = Field(pattern=r'^[0-9a-f]{64}$')
