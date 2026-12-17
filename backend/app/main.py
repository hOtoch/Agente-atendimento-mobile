from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.adapters.inbound.health import router as health_router
from app.adapters.inbound.http.acessos import router as acessos_router
from app.adapters.inbound.http.admin import router as admin_router
from app.adapters.inbound.http.admin_operacao import router as admin_operacao_router
from app.adapters.inbound.http.apontamentos import router as apontamentos_router
from app.adapters.inbound.http.apontamentos_admin import router as apontamentos_admin_router
from app.adapters.inbound.http.auth import router as auth_router
from app.adapters.inbound.http.cadastro_erp import router as cadastro_erp_router
from app.adapters.inbound.http.conexao_erp import router as conexao_erp_router
from app.adapters.inbound.http.config import router as config_router
from app.adapters.inbound.http.erros import registrar_handlers
from app.adapters.inbound.http.eval_admin import router as eval_admin_router
from app.adapters.inbound.http.followup import router as followup_router
from app.adapters.inbound.http.fotos import router as fotos_router
from app.adapters.inbound.http.horario_ia import router as horario_ia_router
from app.adapters.inbound.http.horario_loja import router as horario_loja_router
from app.adapters.inbound.http.ia_loja import router as ia_loja_router
from app.adapters.inbound.http.importacao import router as importacao_router
from app.adapters.inbound.http.importacao import router_loja as importacao_loja_router
from app.adapters.inbound.http.metricas import router as metricas_router
from app.adapters.inbound.http.midias import router as midias_router
from app.adapters.inbound.http.onboarding import router as onboarding_router
from app.adapters.inbound.http.openapi import registrar_openapi
from app.adapters.inbound.http.painel import router as painel_router
from app.adapters.inbound.http.painel import router_visto as painel_visto_router
from app.adapters.inbound.http.perfil_atendimento import router as perfil_atendimento_router
from app.adapters.inbound.http.qualidade import router as qualidade_router
from app.adapters.inbound.http.simulador import router as simulador_router
from app.adapters.inbound.http.vendedores_erp import router as vendedores_erp_router
from app.adapters.inbound.http.webchat import router as webchat_router
from app.adapters.inbound.http.whatsapp import router as whatsapp_router
from app.adapters.inbound.http.whatsapp import router_loja as whatsapp_loja_router
from app.infra.settings import get_settings

app = FastAPI(title="Agente de Atendimento Mobile", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origens_cors,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
registrar_handlers(app)
registrar_openapi(app)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(acessos_router)
app.include_router(admin_operacao_router)
app.include_router(qualidade_router)
app.include_router(apontamentos_admin_router)
app.include_router(eval_admin_router)
app.include_router(apontamentos_router)
app.include_router(config_router)
app.include_router(onboarding_router)
app.include_router(simulador_router)
app.include_router(followup_router)
app.include_router(horario_ia_router)
app.include_router(horario_loja_router)
app.include_router(ia_loja_router)
app.include_router(fotos_router)
app.include_router(conexao_erp_router)
app.include_router(cadastro_erp_router)
app.include_router(vendedores_erp_router)
app.include_router(importacao_router)
app.include_router(importacao_loja_router)
app.include_router(webchat_router)
app.include_router(painel_router)
app.include_router(painel_visto_router)
app.include_router(perfil_atendimento_router)
app.include_router(metricas_router)
app.include_router(midias_router)
app.include_router(whatsapp_router)
app.include_router(whatsapp_loja_router)
