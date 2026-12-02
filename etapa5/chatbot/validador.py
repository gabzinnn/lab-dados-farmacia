"""5.2 Validador: decide se um SQL gerado pelo modelo pode rodar.

Contrato (os testes em etapa5/testes/test_validador.py definem os detalhes):

    validar(sql: str) -> str   devolve o SQL que pode ser executado
    SQLRecusado                exceção para SQL que não pode rodar
"""


class SQLRecusado(Exception):
    pass


def validar(sql: str) -> str:
    raise NotImplementedError
