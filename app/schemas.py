"""Pydantic request/response schemas for ModaFiscal ERP."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class VariantInput(BaseModel):
    id: Optional[int] = None
    sku_variacao: str = ""
    tamanho: str = ""
    cor: str = ""
    gtin_variacao: str = ""
    estoque: int = Field(0, ge=0)
    estoque_minimo: int = Field(3, ge=0)


class ProductInput(BaseModel):
    codigo_interno: str = ""
    descricao: str = ""
    categoria: str = ""
    marca: str = ""
    composicao: str = ""
    ncm: str = ""
    u_com: str = "UN"
    u_trib: str = "UN"
    sem_gtin: bool = False
    gtin: str = ""
    preco_custo: float = Field(0.0, ge=0.0)
    preco_venda: float = Field(0.0, ge=0.0)
    usa_grade: bool = True
    estoque_unico: int = Field(0, ge=0)
    estoque_minimo: int = Field(5, ge=0)
    origem: int = Field(0, ge=0, le=8)
    cest: str = ""
    csosn: str = "102"
    cst_icms: str = "00"
    aliq_icms: float = Field(18.0, ge=0.0, le=100.0)
    red_bc_icms: float = Field(0.0, ge=0.0, le=100.0)
    mva_st: float = Field(0.0, ge=0.0)
    cfop_interno: str = "5102"
    cfop_interestadual: str = "6102"
    cst_pis: str = "49"
    aliq_pis: float = Field(0.0, ge=0.0, le=100.0)
    cst_cofins: str = "49"
    aliq_cofins: float = Field(0.0, ge=0.0, le=100.0)
    cst_ibs_cbs: str = "000"
    c_class_trib: str = "000001"
    aliq_ibs_uf: float = Field(0.10, ge=0.0, le=100.0)
    aliq_ibs_mun: float = Field(0.00, ge=0.0, le=100.0)
    aliq_cbs: float = Field(0.90, ge=0.0, le=100.0)
    aliq_aprox_tributos: float = Field(26.40, ge=0.0, le=100.0)
    ativo: bool = True
    variants: list[VariantInput] = Field(default_factory=list)


class FiscalConfigInput(BaseModel):
    razao_social: str
    nome_fantasia: str
    cnpj: str
    ie: str
    im: str = ""
    crt: int = Field(..., ge=1, le=3)
    uf: str = Field(..., min_length=2, max_length=2)
    cuf: str = "35"
    municipio: str
    cmun: str = "3550308"
    logradouro: str
    numero: str
    complemento: str = ""
    bairro: str
    cep: str
    telefone: str = ""
    ambiente: int = Field(2, ge=1, le=2)
    serie_nfce: int = Field(1, ge=1)
    prox_num_nfce: int = Field(1, ge=1)
    production_numbering_confirmed: bool = False
    serie_nfe: int = Field(1, ge=1)
    prox_num_nfe: int = Field(1, ge=1)
    csc_id: str = "000001"
    csc_token: str = "MODA-FISCAL-SP-2026-CSC"
    cst_pis_padrao: str = "49"
    cst_cofins_padrao: str = "49"
    cst_ipi_padrao: str = ""
    c_enq_ipi_padrao: str = ""
    aliq_ibs_uf_padrao: float = 0.10
    aliq_ibs_mun_padrao: float = 0.00
    aliq_cbs_padrao: float = 0.90


class SaleItemInput(BaseModel):
    product_id: int
    variant_id: Optional[int] = None
    quantidade: int = Field(..., gt=0)
    valor_unitario: Optional[float] = Field(None, ge=0)
    desconto: float = Field(0.0, ge=0.0)


class PaymentInput(BaseModel):
    t_pag: str  # 01=Dinheiro, 03=Crédito, 04=Débito, 17=PIX, 99=Outros
    valor: float = Field(..., gt=0)


class SalePreviewRequest(BaseModel):
    modelo: str = Field("65", pattern="^(55|65)$")
    dest_uf: str = "SP"
    desconto_global: float = Field(0.0, ge=0.0)
    items: list[SaleItemInput] = Field(..., min_length=1)


class SaleEmitRequest(SalePreviewRequest):
    dest_nome: str = "CONSUMIDOR NÃO IDENTIFICADO"
    dest_doc: str = ""
    dest_ie: str = ""
    dest_municipio: str = ""
    dest_endereco: str = ""
    dest_email: str = ""
    payments: list[PaymentInput] = Field(..., min_length=1)
    emitir_como: str = "PREVISAO_EMITIDA"


class CancelSaleRequest(BaseModel):
    justificativa: str = Field(..., min_length=15, max_length=255)
