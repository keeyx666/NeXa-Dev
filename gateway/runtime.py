"""NeXa gateway composition. Public and MCP access are separate, default OFF."""
import os
import re

from .dev_access import DevGateway
from .jobs import Jobs
from .model_router import ModelRouter
from .operations import with_health, with_metrics
from .orchestrator import Orchestrator
from .provider_router import LOCAL_PREFIX, LlamaLocalProvider, OwnerModels
from .ratelimit import RateLimiter
from .revocation import SessionRevocations
from .revocation_api import with_session_revocation
from .session import SessionVerifier
from .worker_health import WorkerHeartbeat
from .lucif import Lucif
from .universal import (ClaudeProvider, GeminiProvider, DeepSeekProvider, GrokProvider, QwenProvider,
                        FlagshipProvider, flagship_members)


class GatewayRuntime:
    def __init__(self, *, owner_subject, verifier, provider, jobs, policy_models=None,
                 public_enabled=False, worker_required=False, worker_max_age=180, mcp_enabled=False,
                 local_provider=None, model_tiers=None, rate_limit_per_minute=0,
                 control_modules=False, tools_enabled=False, tool_allowlist=(),
                 tool_workspace_root=None, tool_timeout=10, tool_skills_root=None,
                 fallback_providers=None):
        if provider is None and local_provider is None:
            raise ValueError('At least one provider is required')
        if public_enabled and (provider is None or policy_models is None):
            raise ValueError('Public access requires a remote provider and owner policy management')
        self.owner_subject = owner_subject
        self.verifier = verifier
        self.provider = OwnerModels(provider, local_provider, fallback=fallback_providers)
        self.jobs = jobs
        # Leave time for catalog lookup and commit after long completions.
        budgets = [getattr(provider, '_deadline', None), getattr(local_provider, '_timeout', None)]
        self._job_lease = min(3600, max([120] + [n + 45 for n in budgets if type(n) is int]))
        self.worker_heartbeat = WorkerHeartbeat(jobs)
        self.public_enabled = public_enabled
        self.model_router = None
        if model_tiers is not None:
            if not isinstance(model_tiers, dict):
                raise ValueError('model_tiers must map tier -> ordered model IDs')
            self.model_router = ModelRouter(self.provider.catalog, model_tiers)
        self.orchestrator = Orchestrator(jobs, router=self.model_router)
        self.public_policy = None
        if policy_models is not None:
            from .public_policy import PublicPolicy
            self.public_policy = PublicPolicy(jobs, policy_models)
        self.rate_limiter = None
        if rate_limit_per_minute:
            self.rate_limiter = RateLimiter(rate_limit_per_minute, window=60.0)
        self.revocations = getattr(verifier, '_revocations', None)
        self.permissions = None
        self.knowledge = None
        self.automation = None
        self.cost = None
        self.feature_flags = None
        if control_modules:
            from .automation import AutomationEngine
            from .cost_guardian import CostGuardian
            from .feature_flags import FeatureFlags
            from .knowledge import KnowledgeBase
            from .permissions import PermissionCenter
            self.permissions = PermissionCenter(jobs)
            self.knowledge = KnowledgeBase(jobs)
            self.automation = AutomationEngine(jobs)
            self.cost = CostGuardian(jobs)
            self.feature_flags = FeatureFlags(jobs)
        self.tool_registry = None
        if tools_enabled:
            from .skills import SkillLoader
            from .tools import TOOLS, UnifiedToolRegistry
            skills = SkillLoader(tool_skills_root) if tool_skills_root else None
            self.tool_registry = UnifiedToolRegistry(
                TOOLS, allowlist=tool_allowlist, workspace_root=tool_workspace_root,
                permissions=self.permissions, timeout=tool_timeout, skills=skills)
        self.gateway = DevGateway(
            jobs, owner_subject=owner_subject, authenticate=self._authenticate_owner,
            active_models=self.provider.catalog, model_active=self.provider.active,
            public_allows=self._public_allows, stream=self.provider.stream,
            rate_limiter=self.rate_limiter, cost=self.cost, knowledge=self.knowledge,
            tools=self.tool_registry,
        )
        app = self.gateway
        if self.public_policy is not None:
            from .public_policy import with_public_policy
            app = with_public_policy(app, self.public_policy, authorize=self._authenticate_owner)
        if public_enabled:
            from .public_access import with_public_jobs
            app = with_public_jobs(app, jobs=jobs, verifier=verifier, store=self.public_policy,
                                   active_models=self._public_models, owner_subject=owner_subject)
        if mcp_enabled:
            from .mcp import with_readonly_mcp
            app = with_readonly_mcp(app, authorize=self._authenticate_owner,
                capabilities=lambda: {'owner_chat': True, 'public_api_enabled': self.public_enabled,
                    'public_attachments': False, 'public_workspaces': False,
                    'mcp_read_only': True, 'mcp_external_servers': False},
                revision=lambda: self.public_policy.current()['revision'] if self.public_policy else 0)
        if self.revocations is not None:
            app = with_session_revocation(app, authorize=self._authenticate_owner,
                                          revocations=self.revocations, verifier=verifier)
        if self.permissions is not None:
            from .owner_ops_api import with_owner_ops
            app = with_owner_ops(app, authorize=self._authenticate_owner,
                                 permissions=self.permissions, knowledge=self.knowledge,
                                 automation=self.automation, cost=self.cost)
        from .orchestrator_api import with_owner_tasks
        app = with_owner_tasks(app, authorize=self._authenticate_owner,
                               orchestrator=self.orchestrator,
                               owner_subject=self.owner_subject)
        if self.feature_flags is not None:
            from .feature_flags import with_feature_flags
            app = with_feature_flags(app, self.feature_flags,
                                     authorize=self._authenticate_owner)
        if tools_enabled:
            from .tools_api import with_tool_registry
            app = with_tool_registry(app, authorize=self._authenticate_owner,
                                     registry=self.tool_registry)
        from .chat_jobs_api import _BEARER
        from .dev_access import _reply

        def guarded(env, start):
            if env.get('PATH_INFO') != '/v1/owner/metrics':
                return app(env, start)
            match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
            try:
                subject = self._authenticate_owner(match[1]) if match else None
            except Exception:
                return _reply(start, 503, {'error': 'authentication_unavailable'})
            if not subject:
                return _reply(start, 401, {'error': 'owner_session_required'})
            return metrics_app(env, start)

        metrics_app = with_metrics(app, jobs.path,
                                   diagnostics=self.provider.diagnostics,
                                   worker_required=worker_required,
                                   worker_max_age=worker_max_age)
        self.application = with_health(guarded, jobs.path, worker_required=worker_required,
                                       worker_max_age=worker_max_age)

    def _authenticate_owner(self, token):
        subject = self.verifier.authenticate_owner(token)
        return subject if subject == self.owner_subject else None

    def _public_models(self):
        return self.provider.remote_catalog()

    def _public_allows(self, subject, model):
        if not self.public_enabled or self.public_policy is None or model.startswith(LOCAL_PREFIX):
            return False
        from .public_access import permits
        return permits(self.public_policy, subject, model)

    def run_one(self, *, lease_seconds=None):
        if lease_seconds is None:
            lease_seconds = self._job_lease
        return self.gateway.run_one(self.provider.generate, lease_seconds=lease_seconds)

    def run_orchestrator(self):
        """Owner background worker: advance autonomous tasks through existing boundaries."""
        return self.orchestrator.run_next(generate=self.provider.generate,
                                          allows=self.gateway.allows)

    def run_automation(self, name, action):
        """Execute one due automation slot. Returns True when the action ran.

        The action string is a named handler, never a shell command: an
        unknown action fails closed so a schedule cannot become code execution.
        """
        handlers = {
            'backup': lambda: True,
            'health': lambda: True,
        }
        handler = handlers.get(action)
        if handler is None:
            return False
        return handler() is True


def _required(environ, name):
    value = environ.get(name)
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise RuntimeError(name + ' is required')
    return value


def _optional_int(environ, name, default, minimum, maximum):
    value = environ.get(name)
    if value is None:
        return default
    if not re.fullmatch(r'[0-9]{1,5}', value):
        raise RuntimeError(name + ' must be a decimal integer')
    number = int(value)
    if not minimum <= number <= maximum:
        raise RuntimeError(name + ' is outside the allowed range')
    return number


def _approved(value, name):
    models = sorted({item.strip() for item in value.split(',') if item.strip()})
    if not models or not all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}', item) for item in models):
        raise RuntimeError(name + ' contains invalid model IDs')
    return models


def _tiers(value):
    """Optional NEXA_MODEL_TIERS config: 'cheap=a,b;standard=c;strong=d'."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise RuntimeError('NEXA_MODEL_TIERS must be a bounded non-empty string')
    tiers = {}
    for group in value.split(';'):
        group = group.strip()
        if not group:
            continue
        name, sep, models = group.partition('=')
        if not sep or not models.strip():
            raise RuntimeError('NEXA_MODEL_TIERS must be tier=model[,model] pairs')
        if name in tiers:
            raise RuntimeError('NEXA_MODEL_TIERS has a duplicate tier')
        tiers[name] = [item.strip() for item in models.split(',') if item.strip()]
    if not tiers:
        raise RuntimeError('NEXA_MODEL_TIERS is empty')
    return tiers


def create_runtime(environ=None):
    environ = os.environ if environ is None else environ
    if any(key.startswith('NEXA_ASTRA_') for key in environ):
        raise RuntimeError('Astra is device-only; gateway configuration is not supported')
    owner = _required(environ, 'NEXA_OWNER_SUBJECT')
    if len(owner) > 256 or not owner.isprintable():
        raise RuntimeError('NEXA_OWNER_SUBJECT is invalid')
    database = _required(environ, 'NEXA_JOBS_DB')
    if not os.path.isabs(database):
        raise RuntimeError('NEXA_JOBS_DB must be an absolute file path')
    revocations = SessionRevocations(database)
    verifier = SessionVerifier(_required(environ, 'NEXA_SESSION_SECRET'),
                               revocations=revocations)
    flag = environ.get('NEXA_OWNER_POLICY', '0')
    public = environ.get('NEXA_PUBLIC_API', '0')
    worker = environ.get('NEXA_WORKER_REQUIRED', '0')
    mcp = environ.get('NEXA_MCP_READONLY', '0')
    if flag not in ('0', '1'):
        raise RuntimeError('NEXA_OWNER_POLICY must be 0 or 1')
    if public not in ('0', '1') or (public == '1' and flag != '1'):
        raise RuntimeError('NEXA_PUBLIC_API requires 0/1 and enabled NEXA_OWNER_POLICY')
    if worker not in ('0', '1'):
        raise RuntimeError('NEXA_WORKER_REQUIRED must be 0 or 1')
    if mcp not in ('0', '1'):
        raise RuntimeError('NEXA_MCP_READONLY must be 0 or 1')
    worker_max_age = _optional_int(environ, 'NEXA_WORKER_MAX_AGE', 180, 30, 600)
    rate_limit = _optional_int(environ, 'NEXA_RATE_LIMIT_PER_MINUTE', 0, 0, 100000)
    control = environ.get('NEXA_CONTROL_MODULES', '0')
    if control not in ('0', '1'):
        raise RuntimeError('NEXA_CONTROL_MODULES must be 0 or 1')
    tools = environ.get('NEXA_TOOLS', '0')
    if tools not in ('0', '1'):
        raise RuntimeError('NEXA_TOOLS must be 0 or 1')
    tool_timeout = _optional_int(environ, 'NEXA_TOOL_TIMEOUT', 10, 1, 30)
    raw_allowlist = environ.get('NEXA_TOOL_ALLOWLIST', '')
    tool_allowlist = raw_allowlist.split(',') if raw_allowlist else []
    if (any(not item or item.strip() != item for item in tool_allowlist)
            or len(set(tool_allowlist)) != len(tool_allowlist)
            or (tool_allowlist and (tools != '1' or control != '1'))):
        raise RuntimeError('Tool allowlist requires NEXA_TOOLS and NEXA_CONTROL_MODULES')
    tool_workspace_root = environ.get('NEXA_TOOL_WORKSPACE_ROOT')
    if tool_workspace_root and not tool_allowlist:
        raise RuntimeError('Workspace root requires explicit tool allowlist')
    tool_skills_root = environ.get('NEXA_TOOL_SKILLS_ROOT')
    if tool_skills_root and not tool_allowlist:
        raise RuntimeError('Skills root requires explicit tool allowlist')
    remote = environ.get('NEXA_REMOTE_PROVIDER', 'lucif')
    if remote not in ('lucif', 'off'):
        raise RuntimeError('NEXA_REMOTE_PROVIDER must be lucif or off')
    local = None
    llama_endpoint = environ.get('NEXA_LOCAL_PROVIDER_URL')
    llama_models = environ.get('NEXA_LOCAL_MODELS')
    if (llama_endpoint is None) != (llama_models is None):
        raise RuntimeError('NEXA_LOCAL_PROVIDER_URL and NEXA_LOCAL_MODELS must be configured together')
    if llama_endpoint is not None:
        native = _approved(_required(environ, 'NEXA_LOCAL_MODELS'), 'NEXA_LOCAL_MODELS')
        llama_timeout = _optional_int(environ, 'NEXA_LOCAL_TIMEOUT', 180, 1, 3600)
        try:
            local = LlamaLocalProvider(llama_endpoint, native, timeout=llama_timeout)
        except ValueError as error:
            raise RuntimeError(str(error)) from None
    if remote == 'off':
        if local is None or flag != '0' or public != '0':
            raise RuntimeError('llama.cpp-local-only mode requires an llama.cpp adapter and both public policy flags off')
        provider, models = None, None
    else:
        models = _approved(_required(environ, 'NEXA_APPROVED_MODELS'), 'NEXA_APPROVED_MODELS')
        if any(model.lower().startswith((LOCAL_PREFIX, 'astra/')) or model.lower() == 'astra' for model in models):
            raise RuntimeError('NEXA_APPROVED_MODELS cannot use the owner-local namespace')
        request_usage = environ.get('NEXA_LUCIF_USAGE', '0')
        if request_usage not in ('0', '1'):
            raise RuntimeError('NEXA_LUCIF_USAGE must be 0 or 1')
        provider = Lucif(_required(environ, 'LUCIF_API_KEY'), models,
                         host=environ.get('NEXA_PROVIDER_HOST', 'lucif.ai'),
                         deadline=_optional_int(environ, 'NEXA_LUCIF_DEADLINE', 240, 30, 900),
                         request_usage=request_usage == '1')
    # Adapter universal owner-only: Claude, Gemini, DeepSeek, Grok dan Qwen lokal (Kelima).
    extras = []
    def _extra(prefix, cls, key_name, models_name):
        api_key = environ.get(key_name)
        raw_models = environ.get(models_name)
        if (api_key is None) != (raw_models is None):
            raise RuntimeError(key_name + ' and ' + models_name + ' must be configured together')
        if api_key is None:
            return None
        approved = _approved(_required(environ, models_name), models_name)
        return cls(api_key, approved)
    claude = _extra('', ClaudeProvider, 'NEXA_CLAUDE_API_KEY', 'NEXA_CLAUDE_MODELS')
    gemini = _extra('', GeminiProvider, 'NEXA_GEMINI_API_KEY', 'NEXA_GEMINI_MODELS')
    deepseek = _extra('', DeepSeekProvider, 'NEXA_DEEPSEEK_API_KEY', 'NEXA_DEEPSEEK_MODELS')
    grok = _extra('', GrokProvider, 'NEXA_GROK_API_KEY', 'NEXA_GROK_MODELS')
    qwen = None
    qwen_models = environ.get('NEXA_QWEN_MODELS')
    if qwen_models:
        qwen_approved = _approved(_required(environ, 'NEXA_QWEN_MODELS'), 'NEXA_QWEN_MODELS')
        qwen = QwenProvider('local-qwen', qwen_approved)
    for adapter in (claude, gemini, deepseek, grok, qwen):
        if adapter is not None:
            extras.append((adapter, ''))
    # Satu model Flagship = isinya gabungan semua provider Kelima.
    members = flagship_members([('Claude', claude), ('Gemini', gemini),
                                ('DeepSeek', deepseek), ('Grok', grok), ('Qwen lokal', qwen)])
    if members:
        extras.insert(0, (FlagshipProvider(members), ''))
    max_active = _optional_int(environ, 'NEXA_MAX_ACTIVE_JOBS', 64, 1, 10000)
    tiers = _tiers(environ.get('NEXA_MODEL_TIERS'))
    return GatewayRuntime(owner_subject=owner, verifier=verifier, provider=provider,
                          jobs=Jobs(database, max_active=max_active),
                          policy_models=models if flag == '1' else None,
                          public_enabled=public == '1', worker_required=worker == '1',
                          worker_max_age=worker_max_age, mcp_enabled=mcp == '1',
                          local_provider=local, model_tiers=tiers,
                          rate_limit_per_minute=rate_limit,
                          control_modules=control == '1', tools_enabled=tools == '1',
                          tool_allowlist=tool_allowlist, tool_workspace_root=tool_workspace_root,
                          tool_timeout=tool_timeout, tool_skills_root=tool_skills_root,
                          fallback_providers=extras or None)


def create_application():
    return create_runtime().application
