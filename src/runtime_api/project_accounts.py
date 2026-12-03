"""Persistent approval records and short-lived server-side API login credentials."""
from sqlalchemy import (Table, Column, String, Text, Boolean, Integer, DateTime, Uuid,
                        ForeignKey, CheckConstraint, select)


def auth_tables(metadata):
    accounts = Table('portal_accounts', metadata,
        Column('id', Uuid, primary_key=True), Column('username', String(48), nullable=False, unique=True),
        Column('password_salt', String(32), nullable=False), Column('password_hash', String(64), nullable=False),
        Column('display_name', String(100), nullable=False), Column('email', String(254), nullable=False),
        Column('company', String(200), nullable=False), Column('requested_site', String(200), nullable=False),
        Column('requested_role', String(8)),
        Column('status', String(16), nullable=False), Column('role', String(8)),
        Column('can_approve', Boolean, nullable=False),
        Column('user_id', Uuid, ForeignKey('users.id'), unique=True),
        Column('organization_id', Uuid, ForeignKey('organizations.id')),
        Column('site_id', Uuid, ForeignKey('sites.id')),
        Column('created_at', DateTime(timezone=True), nullable=False),
        Column('decided_at', DateTime(timezone=True)), Column('decided_by', Uuid, ForeignKey('users.id')),
        Column('decision_reason', Text, nullable=False), Column('version', Integer, nullable=False),
        CheckConstraint("status IN ('pending','approved','rejected')"),
        CheckConstraint("role IS NULL OR role IN ('field','hq')"),
        CheckConstraint("requested_role IS NULL OR requested_role IN ('field','hq')"),
        CheckConstraint("status <> 'approved' OR (user_id IS NOT NULL AND organization_id IS NOT NULL AND site_id IS NOT NULL AND role IS NOT NULL)"))
    tokens = Table('portal_access_tokens', metadata,
        Column('token_sha256', String(64), primary_key=True),
        Column('account_id', Uuid, ForeignKey('portal_accounts.id', ondelete='CASCADE'), nullable=False),
        Column('created_at', DateTime(timezone=True), nullable=False),
        Column('expires_at', DateTime(timezone=True), nullable=False))
    return accounts, tokens


def token_identity(engine, accounts, tokens, users, token_hash, now):
    with engine.connect() as c:
        row = c.execute(select(accounts.c.user_id, accounts.c.organization_id)
            .join(tokens, tokens.c.account_id == accounts.c.id)
            .join(users, users.c.id == accounts.c.user_id)
            .where(tokens.c.token_sha256 == token_hash, tokens.c.expires_at > now,
                   accounts.c.status == 'approved', users.c.is_active.is_(True))).mappings().first()
    if row:
        return {'kind': 'user', 'token_sha256': token_hash,
                'user_id': str(row['user_id']), 'organization_id': str(row['organization_id'])}
    return None
