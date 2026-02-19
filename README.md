# Anti-Fraud Credit Card Analyzer

Sistema anti-fraude que analisa imagens de cartoes de credito utilizando o **Azure Document Intelligence** (modelo `prebuilt-idDocument`) para detectar dados sensiveis expostos como numero do cartao, data de validade e nome do titular.

## Arquitetura

```
Client (imagem) --> FastAPI /analyze --> Azure Document Intelligence --> Analise de risco
                                              |
                                    prebuilt-idDocument
                                              |
                                    Extracao de campos +
                                    OCR scan (Luhn check)
```

### Niveis de Risco

| Nivel      | Condicao                                         |
|------------|--------------------------------------------------|
| `critical` | Numero completo do cartao exposto                |
| `high`     | Cartao detectado + data de validade encontrada    |
| `medium`   | Cartao detectado sem numero exposto               |
| `low`      | Nenhum cartao detectado na imagem                 |

## Estrutura do Projeto

```
anti-fraude-catalog/
├── app/
│   ├── __init__.py
│   ├── config.py            # Configuracao via variaveis de ambiente
│   ├── analyzer.py          # Motor de analise (Azure SDK + Luhn)
│   └── main.py              # API FastAPI
├── tests/
│   ├── __init__.py
│   ├── test_analyzer.py     # Testes do analyzer (19 testes)
│   └── test_api.py          # Testes da API (11 testes)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
├── .env.example
└── .dockerignore
```

## Pre-requisitos

- Docker e Docker Compose
- Conta Azure com recurso **Document Intelligence** criado

### Criar o recurso no Azure

1. Acesse o [Portal Azure](https://portal.azure.com)
2. Crie um recurso **Document Intelligence** (antigo Form Recognizer)
3. Copie o **Endpoint** e a **Key** da aba "Keys and Endpoint"

## Configuracao

Copie o arquivo de exemplo e preencha com suas credenciais:

```bash
cp .env.example .env
```

Edite o `.env`:

```env
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://seu-recurso.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=sua-chave-aqui
```

## Executando com Docker Compose

### Subir o servico

```bash
docker compose up --build -d
```

O servico estara disponivel em `http://localhost:8000`.

### Parar o servico

```bash
docker compose down
```

### Executar os testes

```bash
docker compose --profile test run tests
```

## Endpoints da API

### `GET /health`

Verifica o status do servico.

**Resposta:**

```json
{
  "status": "healthy",
  "azure_configured": true
}
```

### `POST /analyze`

Analisa uma imagem de cartao de credito.

**Formatos aceitos:** JPEG, PNG, BMP, TIFF, PDF (max 10 MB)

**Exemplo com curl:**

```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@cartao.jpg"
```

**Resposta (cartao com numero exposto):**

```json
{
  "is_card_detected": true,
  "card_number_exposed": true,
  "card_number_masked": "************1486",
  "expiry_date_found": true,
  "cardholder_name": "JOHN DOE",
  "issuer": "VISA",
  "fraud_risk": "critical",
  "warnings": [
    "CRITICAL: Full credit card number detected in the image.",
    "Expiration date detected in the image."
  ]
}
```

**Resposta (documento limpo):**

```json
{
  "is_card_detected": false,
  "card_number_exposed": false,
  "card_number_masked": "",
  "expiry_date_found": false,
  "cardholder_name": "",
  "issuer": "",
  "fraud_risk": "low",
  "warnings": []
}
```

### Codigos de erro

| Codigo | Descricao                                |
|--------|------------------------------------------|
| 400    | Tipo de arquivo nao suportado ou > 10 MB |
| 502    | Falha na comunicacao com o Azure         |
| 503    | Credenciais Azure nao configuradas       |

## Documentacao interativa

Com o servico rodando, acesse:

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

## Como funciona a deteccao

1. A imagem e enviada ao Azure Document Intelligence usando o modelo `prebuilt-idDocument`
2. O modelo extrai campos estruturados (numero do cartao, validade, nome, emissor)
3. Alem dos campos do modelo, o texto OCR completo e escaneado com regex para encontrar sequencias numericas de 13-19 digitos
4. Cada sequencia encontrada e validada com o **algoritmo de Luhn** para confirmar que e um numero de cartao real
5. O nivel de risco e calculado com base nos dados expostos

## Desenvolvimento local (sem Docker)

```bash
# Criar ambiente virtual
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
.venv\Scripts\activate     # Windows

# Instalar dependencias
pip install -r requirements.txt

# Rodar testes
pytest tests/ -v

# Rodar o servico
uvicorn app.main:app --reload
```

## Tecnologias

- **Python 3.12**
- **FastAPI** - Framework web
- **Azure Document Intelligence SDK** - Extracao de dados de documentos
- **Algoritmo de Luhn** - Validacao de numeros de cartao
- **Docker / Docker Compose** - Containerizacao
- **pytest** - Testes unitarios
