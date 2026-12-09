"""Monta a linha de cadastro de um ativo: cada coluna pela primeira fonte preenchida.

A ordem das fontes de cada coluna esta em `layout.py` (e na aba Dicionario).
Aqui ficam tambem os impedimentos e avisos que nascem do conteudo das fontes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from cadastro_listados import anbima, layout, taxa, util
from cadastro_listados.regras import Classificacao, Regras, informado
from cadastro_listados.universo import AVISO, IMPEDIMENTO, Ativo, Ocorrencia, mesmo_codigo

ATIVO = "Ativo"
# Colunas que so a ANBIMA preenche: com a ANBIMA desligada na configuracao elas nao sao cobradas.
SO_DA_ANBIMA = {"fundo_codigo_anbima", "classe_codigo_anbima", "taxa_global"}
# Colunas calculadas sobre um dado da ANBIMA (tributacao, tipo de investidor): sem a classe na ANBIMA
# a falta delas ja esta dita em "Fora da ANBIMA" e nao e repetida.
DERIVADAS_DA_ANBIMA = {"descricao_ir", "descricao_iof", "publico_alvo"}
_SIM_NAO = {"s": "SIM", "sim": "SIM", "n": "NÃO", "nao": "NÃO"}


@dataclass
class Linha:
    ativo: Ativo
    valores: dict = field(default_factory=dict)        # chave do layout -> valor
    origens: dict = field(default_factory=dict)        # chave do layout -> fonte que preencheu
    ocorrencias: list[Ocorrencia] = field(default_factory=list)
    prestadores: list[tuple[str, str, str]] = field(default_factory=list)  # (papel, CNPJ, nome)
    xp: str = ""                                       # motivo de ser fundo XP; vazio = nao e
    base: dict | None = None                           # a linha da base interna, quando o ativo ja esta cadastrado
    casamento: str = ""                                # a regra que casou o ativo com a linha da base
    classificacao: Classificacao = field(default_factory=Classificacao)  # o que a regra diz, mesmo com a casa por cima

    @property
    def impedida(self) -> bool:
        return any(o.gravidade == IMPEDIMENTO for o in self.ocorrencias)

    def completo(self) -> dict:
        """Os valores de hoje sobre os da base: valor novo vazio nunca apaga o que esta cadastrado."""
        base = self.base or {}
        return {chave: self.valores.get(chave) if self.valores.get(chave) not in ("", None) else base.get(chave, "")
                for chave in layout.CHAVES}

    @property
    def rotulo(self) -> str:
        return self.valores.get("ticker") or self.ativo.sigla or util.cnpj_mascara(self.ativo.cnpj_b3)


def _sim_nao(valor) -> str:
    return _SIM_NAO.get(util.chave_texto(valor), "")


def _mes(data) -> int | str:
    iso = util.data_iso(data)
    return int(iso[5:7]) if iso else ""


def montar_linha(ativo: Ativo, cfg: dict, regras: Regras, da_casa: dict, benchmark: dict, anbima_estado: str,
                 taxas: dict | None = None, hoje: date | None = None) -> Linha:
    """`anbima_estado`: "ok", "desligada" (pela configuracao) ou "indisponivel" (falhou nesta execucao).

    `benchmark`: {valor, fonte, falta, avisos} decidido por `indice.decidir`.
    `taxas`: {valores, fontes, falta, avisos} decidido por `taxa.decidir`; sem ele, so a ANBIMA.
    `da_casa`: as classificacoes do ativo; None quando o arquivo nao existe ou a funcionalidade esta desligada.
    `hoje`: a data da execucao, que conta o prazo dos indices de vencimento unico (NTN-B 2030).
    """
    linha = Linha(ativo, ocorrencias=list(ativo.ocorrencias))
    fundo, classe, sub = ativo.fundo or {}, ativo.classe or {}, ativo.subclasse or {}
    af, ac, asub = ativo.anb_fundo or {}, ativo.anb_classe or {}, ativo.anb_subclasse or {}
    perfil = (asub.get("perfil") or asub.get("perfil_complementar") or {}) if asub else (ac.get("perfil_complementar") or {})
    tem_subclasse = bool(sub or asub)

    def por(chave: str, *candidatos, conferir: bool = False) -> None:
        """Fica a primeira fonte preenchida; com `conferir`, fontes que divergem geram aviso."""
        preenchidos = [(v, f) for v, f in candidatos if v not in ("", None)]
        linha.valores[chave], linha.origens[chave] = preenchidos[0] if preenchidos else ("", "")
        if conferir and len({util.chave_texto(v) for v, _ in preenchidos}) > 1:
            ativo_txt = "; ".join(f"{f}: {v}" for v, f in preenchidos)
            linha.ocorrencias.append(Ocorrencia(AVISO, "Fontes divergem", f"{layout.rotulo(chave)}: {ativo_txt} (ficou a primeira)",
                                                chave, " e ".join(f for _, f in preenchidos)))

    # --- Fundo -------------------------------------------------------------------------------
    por("fundo_tipo_produto", (cfg["rotulo"], "configuração"))
    por("fundo_cnpj", (util.cnpj_mascara(fundo.get("CNPJ_Fundo")), "CVM"), (util.cnpj_mascara(af.get("identificador_fundo")), "ANBIMA"))
    por("fundo_codigo_anbima", (util.texto(af.get("codigo_fundo")), "ANBIMA"))
    por("fundo_razao_social", (util.texto(fundo.get("Denominacao_Social")), "CVM"), (util.texto(af.get("razao_social_fundo")), "ANBIMA"))
    por("fundo_status", (ATIVO, "regra"))
    por("fundo_data_inicio", (util.data_iso(fundo.get("Data_Constituicao")), "CVM"), (util.data_iso(fundo.get("Data_Registro")), "CVM"))
    for chave in ("fundo_domicilio", "fundo_duracao", "fundo_duracao_extensao", "fundo_giin"):
        por(chave)
    por("fundo_mes_encerramento", (_mes(fundo.get("Data_Fim_Exercicio_Social")), "CVM"))
    adm_anbima, gestor_anbima = anbima.prestador(af.get("prestadores_fundo"), "ADMINISTRADOR"), anbima.prestador(af.get("prestadores_fundo"), "GESTOR")
    # O gestor pode ser pessoa fisica na CVM; ai o campo traz CPF, que nao entra como CNPJ.
    gestor_cvm = util.cnpj(fundo.get("CPF_CNPJ_Gestor")) if util.chave_texto(fundo.get("Tipo_Pessoa_Gestor")) != "pf" else ""
    por("administrador", (util.cnpj_mascara(fundo.get("CNPJ_Administrador")), "CVM"), (util.cnpj_mascara(adm_anbima[0]), "ANBIMA"), conferir=True)
    por("gestora", (util.cnpj_mascara(gestor_cvm), "CVM"), (util.cnpj_mascara(gestor_anbima[0]), "ANBIMA"), conferir=True)
    por("auditor", (util.cnpj_mascara(classe.get("CNPJ_Auditor")), "CVM"))
    nomes = {"administrador": util.texto(fundo.get("Administrador")) if linha.origens["administrador"] == "CVM" else adm_anbima[1],
             "gestora": util.texto(fundo.get("Gestor")) if linha.origens["gestora"] == "CVM" else gestor_anbima[1],
             "auditor": util.texto(classe.get("Auditor"))}
    linha.prestadores = [(papel, linha.valores[chave], nomes[chave]) for chave, papel in layout.PRESTADORES if linha.valores[chave]]

    # --- Classe ------------------------------------------------------------------------------
    por("classe_cnpj", (util.cnpj_mascara(classe.get("CNPJ_Classe")), "CVM"), (util.cnpj_mascara(ac.get("identificador_classe")), "ANBIMA"))
    por("classe_codigo_anbima", (util.texto(ac.get("codigo_classe")), "ANBIMA"))
    por("classe_razao_social", (util.texto(classe.get("Denominacao_Social")), "CVM"), (util.texto(ac.get("razao_social_classe")), "ANBIMA"))
    por("classe_status", (ATIVO, "regra"))
    # Na CVM, a Data_Inicio da classe de um fundo anterior a RCVM 175 e a data da adaptacao
    # (227 de 255 ETFs em 07/10/2026; BOVA11: 23/04/2025 contra atividade desde 28/11/2008).
    inicio_cvm = util.data_iso(classe.get("Data_Inicio"))
    if inicio_cvm and inicio_cvm == util.data_iso(fundo.get("Data_Adaptacao_RCVM175")):
        inicio_cvm = util.data_iso(fundo.get("Data_Constituicao"))
    por("classe_data_inicio", (util.data_iso(ac.get("data_inicio_atividade_classe")), "ANBIMA"), (inicio_cvm, "CVM"))
    por("classificacao_cvm", (informado(ac.get("categoria_cvm")), "ANBIMA"), (util.texto(classe.get("Classificacao")), "CVM"))
    if ac:  # a ANBIMA responde pela classe: "Nao se Aplica" sai vazio e o nome nao e consultado
        por("sufixo_cvm", (anbima.sufixos(ac), "ANBIMA"))
    else:
        por("sufixo_cvm", (regras.sufixo_do_nome(linha.valores["classe_razao_social"]), "regra sobre a razão social"))
    por("tipo_anbima", (informado(ac.get("tipo_anbima")), "ANBIMA"), (util.texto(classe.get("Classificacao_Anbima")), "CVM"))
    por("classe_anbima", (informado(ac.get("nivel1_categoria")), "ANBIMA"))
    por("categoria_anbima", (informado(ac.get("nivel2_categoria")), "ANBIMA"))
    por("subcategoria_anbima", (informado(ac.get("nivel3_subcategoria")), "ANBIMA"))
    por("foco_operacional", (informado(ac.get("foco_atuacao")), "ANBIMA"))
    por("tipo_gestao", (regras.gestao(cfg.get("gestao_padrao", ""), linha.valores["tipo_anbima"], linha.valores["classe_razao_social"]), "regra"))
    por("tipo_condominio", (informado(ac.get("forma_condominio")), "ANBIMA"),
        (util.texto((sub or classe).get("Forma_Condominio") or classe.get("Forma_Condominio")), "CVM"), conferir=True)
    por("esg", (_sim_nao(classe.get("Classe_ESG")), "CVM"), (_sim_nao(ac.get("fundo_esg")), "ANBIMA"), conferir=True)
    tributacao = regras.tributacao(ativo.produto, linha.valores["tipo_anbima"], ac.get("tributacao_perseguida"))
    por("tipo_tributacao", (tributacao["tipo"], tributacao["origem"]))
    por("descricao_ir", (tributacao["ir"], "regra"))
    por("descricao_iof", (tributacao["iof"], "regra"))
    por("benchmark", (benchmark.get("valor", ""), benchmark.get("fonte", "")))

    # --- Complemento de classe ou subclasse --------------------------------------------------
    por("eh_subclasse", ("SIM" if tem_subclasse else "NÃO", "regra"))
    por("subclasse_nome", (util.texto(sub.get("Denominacao_Social")), "CVM"), (util.texto(asub.get("nome_comercial_subclasse")), "ANBIMA"))
    # Os codigos do bloco sao so os da subclasse: sem subclasse ficam vazios (ver layout.SE_SUBCLASSE).
    por("sub_codigo_anbima", (util.texto(asub.get("codigo_subclasse")), "ANBIMA"))
    por("sub_codigo_cvm", (util.texto(sub.get("Codigo_CVM")), "CVM"))
    por("sub_status", (ATIVO, "regra"))
    por("ticker", (ativo.ticker, "B3"))
    por("isin", (ativo.isin, "B3"))
    por("tipo_investidor", (informado(perfil.get("tipo_investidor")), "ANBIMA"))
    por("publico_alvo", (util.texto((sub or classe).get("Publico_Alvo") or classe.get("Publico_Alvo")), "CVM"),
        (regras.publico(linha.valores["tipo_investidor"]), "regra sobre a ANBIMA"))
    por("tipo_cota", (informado(perfil.get("calculo_cota")), "ANBIMA"))
    taxas = taxas or taxa.decidir(ativo, None, "o regulamento não foi consultado", anbima_estado, usar=False)
    for chave in ("taxa_global", "taxa_global_maxima", "taxa_administracao", "taxa_administracao_maxima", "taxa_gestao", "taxa_custodia"):
        por(chave, (taxas["valores"].get(chave), taxas["fontes"].get(chave, "")))
    por("taxa_performance", (anbima.performance(asub if (asub and asub.get("taxa_performance")) else ac), "ANBIMA"))

    # --- Distribuicao ------------------------------------------------------------------------
    por("nome_comercial_fundo", (util.texto(af.get("nome_comercial_fundo")), "ANBIMA"), (linha.valores["fundo_razao_social"], "razão social"))
    por("nome_comercial_classe", (util.texto(ac.get("nome_comercial_classe")), "ANBIMA"), (linha.valores["classe_razao_social"], "razão social"))
    por("nome_comercial_subclasse", (util.texto(asub.get("nome_comercial_subclasse")), "ANBIMA"))
    # Classificacao Patrimonial = fator de risco. A regra preenche; a casa, quando preenche, prevalece
    # e a diferenca vira aviso (docs/racional-classificacao.md).
    casa = da_casa or {}
    linha.classificacao = regras.classificar([linha.valores["benchmark"], linha.valores["classe_razao_social"],
                                              linha.valores["nome_comercial_classe"], ativo.nome_b3],
                                             linha.valores["tipo_anbima"], ativo.categoria_b3, ativo.tipo_b3, hoje)
    por("classificacao_patrimonial", (util.texto(casa.get("classificacao_patrimonial")), "classificações da casa"),
        (linha.classificacao.fator, "regra"), conferir=True)
    if linha.origens["classificacao_patrimonial"] == "classificações da casa" \
            and not regras.fator_valido(linha.valores["classificacao_patrimonial"]):
        linha.ocorrencias.append(Ocorrencia(AVISO, "Classificação Patrimonial fora das opções",
                                            f"{linha.valores['classificacao_patrimonial']}: as opções são {', '.join(regras.fatores)}",
                                            "classificacao_patrimonial", "entrada/classificacoes.xlsx"))
    for chave in layout.SO_DA_CASA:
        por(chave, (util.texto(casa.get(chave)), "classificações da casa"))
    por("estrategia", (linha.classificacao.estrategia, "regra"))
    por("foco_geografico", (linha.classificacao.foco, "regra"))

    _ocorrencias(linha, cfg, regras, taxas, benchmark, anbima_estado, da_casa is not None)
    return linha


def _ocorrencias(linha: Linha, cfg: dict, regras: Regras, taxas: dict, benchmark: dict, anbima_estado: str,
                 cobrar_da_casa: bool) -> None:
    ativo, valores = linha.ativo, linha.valores
    obrigatorios = [c for c in cfg["obrigatorios"] if not (anbima_estado == "desligada" and c in SO_DA_ANBIMA)]

    def ocorrer(gravidade, titulo, motivo, campo="", fontes=""):
        linha.ocorrencias.append(Ocorrencia(gravidade, titulo, motivo, campo, fontes))

    def gravidade_de(campo: str) -> str:
        return IMPEDIMENTO if campo in obrigatorios else AVISO

    ligado = bool(ativo.cnpj_b3) and (ativo.classe is not None or ativo.fundo is not None)
    # Sem a ANBIMA a taxa pode ter saido do regulamento: ai ela nao entra na lista do que fica sem fonte.
    sem_fonte = "os códigos ANBIMA, " + ("" if valores.get("taxa_global") not in ("", None) else "a taxa, ")         + "a classificação e os nomes comerciais"
    if anbima_estado == "indisponivel":
        ocorrer(IMPEDIMENTO, "Fonte indisponível", f"a ANBIMA não respondeu nesta execução: ficam sem fonte {sem_fonte}",
                "fundo_codigo_anbima", "ANBIMA")
    elif anbima_estado == "ok" and ligado and ativo.anb_classe is None:
        ocorrer(IMPEDIMENTO if SO_DA_ANBIMA & set(obrigatorios) else AVISO, "Fora da ANBIMA",
                f"o CNPJ {util.cnpj_mascara(ativo.cnpj_classe)} não foi encontrado na API de fundos: ficam sem fonte {sem_fonte}",
                "fundo_codigo_anbima", "ANBIMA")
    elif anbima_estado == "ok" and ativo.anb_classe is not None:
        na_anbima = util.texto((ativo.anb_classe.get("perfil_complementar") or {}).get("codigo_b3")).upper()
        if na_anbima and ativo.ticker and not mesmo_codigo(na_anbima, ativo) and ativo.anb_subclasse is None:
            ocorrer(AVISO, "Código B3 da ANBIMA diferente do ticker", f"a ANBIMA registra {na_anbima} para a classe de {ativo.ticker}", "ticker", "ANBIMA")
    falta = taxas.get("falta")
    # "Sem taxa" com a classe fora da ANBIMA (ou a ANBIMA fora) ja esta dito na linha da ANBIMA; "Taxa escalonada" nao.
    if ligado and falta and (falta[0] != "Sem taxa" or (anbima_estado == "ok" and ativo.anb_classe is not None)):
        ocorrer(gravidade_de("taxa_global"), falta[0], falta[1], "taxa_global", falta[2])
    for titulo, motivo, fontes in taxas.get("avisos") or []:
        ocorrer(AVISO, titulo, motivo, "taxa_global", fontes)
    if ligado and not valores["benchmark"]:
        ocorrer(gravidade_de("benchmark"), "Sem benchmark", benchmark.get("falta") or "índice ausente nas fontes", "benchmark",
                "leituras em cache; ANBIMA; CVM; regulamento")
    for titulo, motivo in benchmark.get("avisos") or []:
        ocorrer(AVISO, titulo, motivo, "benchmark", benchmark.get("fonte", ""))
    # Um campo obrigatorio vazio que ja tem ocorrencia propria nao e repetido.
    explicados = {o.campo for o in linha.ocorrencias if o.gravidade == IMPEDIMENTO}
    if "isin" in explicados:
        explicados.add("ticker")  # fora do arquivo de instrumentos faltam os dois, pelo mesmo motivo
    sem_base = not ligado or anbima_estado == "indisponivel" or (anbima_estado == "ok" and ativo.anb_classe is None)
    for campo in obrigatorios:
        if valores.get(campo) in ("", None) and campo not in explicados:
            coluna = layout.POR_CHAVE[campo]
            if sem_base and (not ligado or campo in SO_DA_ANBIMA or coluna.fonte.startswith("ANBIMA")):
                continue  # a causa (sem CNPJ, fora da CVM, fora da ANBIMA) ja esta dita em uma linha
            ocorrer(IMPEDIMENTO, "Campo obrigatório vazio", f"{layout.rotulo(campo)} sem valor nas fontes", campo,
                    "; ".join(f for f in (coluna.fonte, coluna.reserva) if f and f != "—"))
    if ligado:
        cobrados = ("aviso", layout.SE_SUBCLASSE) if valores.get("eh_subclasse") == "SIM" else ("aviso",)
        vazios = [c.titulo for c in layout.COLUNAS if c.se_faltar in cobrados and c.chave not in layout.SO_DA_CASA
                  and c.chave not in obrigatorios and valores.get(c.chave) in ("", None)
                  and not ((c.fonte.startswith("ANBIMA") or c.chave in DERIVADAS_DA_ANBIMA) and ativo.anb_classe is None)]
        if vazios:
            ocorrer(AVISO, "Campos sem valor nas fontes", ", ".join(vazios))
        # Sem o arquivo de classificacoes a falta e uma so, dita no resumo, e nao uma por ativo.
        da_casa = [layout.POR_CHAVE[c].titulo for c in layout.SO_DA_CASA if not valores.get(c)] if cobrar_da_casa else []
        if da_casa:
            ocorrer(AVISO, "Classificação da casa ausente", ", ".join(da_casa), fontes="entrada/classificacoes.xlsx")
    motivo, raiz_nova = regras.xp([(papel, cnpj, nome) for papel, cnpj, nome in linha.prestadores if papel != "Auditor"])
    linha.xp = motivo
    if raiz_nova:
        ocorrer(AVISO, "Raiz de CNPJ XP fora da tabela", f"{motivo}: acrescente a raiz em regras.toml [xp]", fontes="regras.toml")
