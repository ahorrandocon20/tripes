# Contribuir

Gracias por ayudar. El proyecto sigue un flujo sencillo: primero una issue, luego un pull request que la cierra.

## 1. Abre primero una issue

Usa el formulario de Bug o de Feature y espera respuesta antes de escribir código, para acordar el cambio antes de dedicarle tiempo. Las erratas y los arreglos pequeños de documentación pueden ir directos a un pull request.

## 2. Prepara el entorno

Haz un fork, crea una rama con cualquier nombre e instala el proyecto con [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run tripes --help
```

Para tocar la web hace falta además Node y [pnpm](https://pnpm.io/):

```sh
pnpm --dir web install
pnpm --dir web dev
```

## 3. Haz el cambio

- Tests sin red, con respuestas falsas o recortadas: ninguna petición a Renfe, Alsa, Ryanair ni Vueling.
- Los scripts y agentes leen el JSON, así que añade campos en lugar de renombrarlos o quitarlos.
- No subas nunca datos reales de viajeros o reservas, capturas HAR, billetes ni tokens.

Antes de hacer push:

```sh
uv run pytest -q
uvx ruff check .
pnpm --dir web build   # si has tocado web/
```

## 4. Abre el pull request

- Título en formato [Conventional Commits](https://www.conventionalcommits.org/es/): `tipo: descripción`, p. ej. `fix: rechazar fechas pasadas`. Tipos: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `style`, `revert`.
- El cuerpo empieza con `Closes #N`, la issue que resuelve.
- La CI comprueba el título, ruff, los tests y el build de la web. Tiene que estar en verde para fusionar.

Los pull requests se fusionan con squash: el título pasa a ser el commit en `main`, así que los commits de tu rama pueden tener cualquier mensaje.

## Código de conducta

Este proyecto sigue el [Código de conducta](CODE_OF_CONDUCT.md).
