"""
Mapeador de categorias da API do Pierre Finance -> 15 categorias oficiais do P&L.
Suporta regras customizadas do Firestore (`category_mappings/{pierreCategory}`).
"""

from __future__ import annotations

import unicodedata
from typing import Optional

# Transferências internas / pagamentos de fatura que não devem entrar no P&L
IGNORE_KEYWORDS = (
    "transferencia mesma titularidade",
    "transferencia entre contas",
    "transferencia propria",
    "transferencia enviada para a conta",
    "transferencia recebida da conta",
    "transferencia - ted",
    "pagamento de fatura",
    "pagamento efetuado",
    "credit card payment",
    "internal transfer",
    "investimento automatico",
    "rendimento automatico",
    "resgate",
    "aplicacao",
)

# Categorias inteiras do Pierre que representam movimentação entre contas (não são P&L)
IGNORE_CATEGORIES = {
    "transferencias",
    "transferencia",
    "transferencia mesma titularidade",
    "transferencia - ted",
    "transferencia - pix",
    "pagamento de cartao",
    "investimento automatico",
    "investimentos",
}

# Mapa padrão (chaves normalizadas em minúsculo sem acento)
DEFAULT_CATEGORY_MAP: dict[str, tuple[str, str]] = {
    # Receitas
    "salario": ("RECEITA", "Salário"),
    "salary": ("RECEITA", "Salário"),
    "remuneracao": ("RECEITA", "Salário"),
    "pro-labore": ("RECEITA", "Salário"),
    "renda": ("RECEITA", "Outros"),
    "income": ("RECEITA", "Outros"),
    "dividendos": ("RECEITA", "Outros"),
    "juros de rendimentos de dividendos": ("RECEITA", "Outros"),
    "reembolso": ("RECEITA", "Outros"),
    # Custos (13 categorias oficiais)
    "educacao": ("CUSTO", "Educação"),
    "education": ("CUSTO", "Educação"),
    "cursos": ("CUSTO", "Educação"),
    "cursos online": ("CUSTO", "Educação"),
    "transporte": ("CUSTO", "Transporte"),
    "transport": ("CUSTO", "Transporte"),
    "uber": ("CUSTO", "Transporte"),
    "combustivel": ("CUSTO", "Transporte"),
    "postos de gasolina": ("CUSTO", "Transporte"),
    "veiculo": ("CUSTO", "Transporte"),
    "saude": ("CUSTO", "Saúde e Bem-estar"),
    "saude e bem-estar": ("CUSTO", "Saúde e Bem-estar"),
    "health": ("CUSTO", "Saúde e Bem-estar"),
    "farmacia": ("CUSTO", "Saúde e Bem-estar"),
    "academia": ("CUSTO", "Saúde e Bem-estar"),
    "alimentacao": ("CUSTO", "Alimentação"),
    "food": ("CUSTO", "Alimentação"),
    "restaurante": ("CUSTO", "Alimentação"),
    "restaurantes, bares e lanchonetes": ("CUSTO", "Alimentação"),
    "supermercado": ("CUSTO", "Alimentação"),
    "mercado": ("CUSTO", "Alimentação"),
    "delivery": ("CUSTO", "Alimentação"),
    "moradia": ("CUSTO", "Moradia"),
    "housing": ("CUSTO", "Moradia"),
    "aluguel": ("CUSTO", "Moradia"),
    "condominio": ("CUSTO", "Moradia"),
    "casa": ("CUSTO", "Moradia"),
    "compras": ("CUSTO", "Compras"),
    "shopping": ("CUSTO", "Compras"),
    "vestuario": ("CUSTO", "Compras"),
    "financas": ("CUSTO", "Finanças"),
    "finance": ("CUSTO", "Finanças"),
    "tarifas": ("CUSTO", "Finanças"),
    "juros": ("CUSTO", "Finanças"),
    "lazer": ("CUSTO", "Lazer"),
    "entertainment": ("CUSTO", "Lazer"),
    "viagem": ("CUSTO", "Lazer"),
    "entretenimento": ("CUSTO", "Lazer"),
    "doacoes": ("CUSTO", "Doações"),
    "donations": ("CUSTO", "Doações"),
    "servicos digitais": ("CUSTO", "Serviços-Digitais"),
    "servicos-digitais": ("CUSTO", "Serviços-Digitais"),
    "assinaturas": ("CUSTO", "Serviços-Digitais"),
    "subscriptions": ("CUSTO", "Serviços-Digitais"),
    "streaming": ("CUSTO", "Serviços-Digitais"),
    "seguros": ("CUSTO", "Seguros"),
    "insurance": ("CUSTO", "Seguros"),
    "impostos": ("CUSTO", "Impostos e taxas"),
    "impostos e taxas": ("CUSTO", "Impostos e taxas"),
    "taxes": ("CUSTO", "Impostos e taxas"),
}


def _norm(text: Optional[str]) -> str:
    if not text:
        return ""
    return (
        unicodedata.normalize("NFKD", str(text))
        .encode("ascii", "ignore")
        .decode("ascii")
        .strip()
        .lower()
    )


def map_pierre_transaction(
    pierre_category: Optional[str],
    description: Optional[str],
    amount_brl: float,
    firestore_overrides: Optional[dict[str, dict]] = None,
) -> tuple[str, str]:
    """
    Retorna (pl_group, pl_category) onde pl_group in {'RECEITA', 'CUSTO', 'IGNORAR'}.
    """
    cat_norm = _norm(pierre_category)
    desc_norm = _norm(description)

    # 1. Regras customizadas do usuário no Firestore têm prioridade máxima
    if firestore_overrides:
        for key in (pierre_category or "", cat_norm):
            if key in firestore_overrides:
                rule = firestore_overrides[key]
                return rule.get("pl_group", "IGNORAR"), rule.get("pl_category", "Outros")

    # 2. Ignora transferências internas, investimentos automáticos e pagamentos de fatura
    combined = f"{cat_norm} {desc_norm}"
    if cat_norm in IGNORE_CATEGORIES or any(kw in combined for kw in IGNORE_KEYWORDS):
        return "IGNORAR", "Transferência/Interno"

    # 3. Mapa padrão por categoria do Pierre
    if cat_norm in DEFAULT_CATEGORY_MAP:
        grp, cat = DEFAULT_CATEGORY_MAP[cat_norm]
        # Garante consistência com o sinal do valor
        if amount_brl > 0 and grp == "CUSTO":
            return "RECEITA", "Outros"
        return grp, cat

    # 4. Fallback por palavras-chave na categoria
    for key, (grp, cat) in DEFAULT_CATEGORY_MAP.items():
        if key in cat_norm:
            return grp, cat

    # 5. Fallback final pelo sinal da transação
    if amount_brl >= 0:
        return "RECEITA", "Outros"
    return "CUSTO", "Outros"
