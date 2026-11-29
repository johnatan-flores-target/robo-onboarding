import hashlib
import hmac
import secrets
import string


def gerar_senha_temporaria(tamanho: int = 12) -> str:
    """Senha aleatória com maiúscula, minúscula e número, gerada com fonte criptográfica."""
    alfabeto = string.ascii_letters + string.digits
    while True:
        senha = "".join(secrets.choice(alfabeto) for _ in range(tamanho))
        if any(c.islower() for c in senha) and any(c.isupper() for c in senha) and any(c.isdigit() for c in senha):
            return senha


def hash_senha(senha: str) -> str:
    """PBKDF2-SHA256 com sal aleatório: a senha em si nunca é guardada."""
    sal = secrets.token_bytes(16)
    derivada = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, 200_000)
    return f"{sal.hex()}${derivada.hex()}"


def conferir_senha(senha: str, armazenada: str) -> bool:
    sal_hex, derivada_hex = armazenada.split("$")
    derivada = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal_hex), 200_000)
    return hmac.compare_digest(derivada.hex(), derivada_hex)


def comparar_seguro(a: str, b: str) -> bool:
    """Comparação em tempo constante, para o tempo de resposta não revelar o valor certo."""
    return hmac.compare_digest(a.encode(), b.encode())
