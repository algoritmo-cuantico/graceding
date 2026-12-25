# GRACEDING

![Grace mira las velas, piensa con Claude y opera por ti](imagenes/portada.jpg)

Grace es un programa para Windows que opera opciones binarias de un minuto con la inteligencia de Claude. Lee las velas, mira el gráfico, decide si sube, si baja o si no entra, y te explica por qué.

**Hecha por un venezolano** 🇻🇪

▶️ **Canal de YouTube:** [Algoritmo Cuántico](https://www.youtube.com/@AlgoritmoCu%C3%A1ntico)

**Mírala funcionando:**

[![Video: dejé que Claude hiciera trading por mí](imagenes/video.jpg)](https://youtu.be/f_rGAk7RxzI)

## Descargar

| Plataforma | Instalador |
|---|---|
| Exnova | [GRACEDING-EXNOVA.exe](https://github.com/algoritmo-cuantico/graceding/releases/latest/download/GRACEDING-EXNOVA.exe) |
| IQ Option | [GRACEDING-IQ-OPTION.exe](https://github.com/algoritmo-cuantico/graceding/releases/latest/download/GRACEDING-IQ-OPTION.exe) |
| CasaTrade | [GRACEDING-CASATRADE.exe](https://github.com/algoritmo-cuantico/graceding/releases/latest/download/GRACEDING-CASATRADE.exe) |

Para Windows, unos 230 MB cada uno. También está la [página de Grace](https://gracedingapp.blogspot.com).

Los instaladores no están firmados, así que Windows puede avisar que no conoce el programa. Si quieres revisar qué hace antes de abrirlo, para eso está aquí el código.

## Cómo funciona

![Grace leyendo el gráfico en Exnova](imagenes/operando.jpg)

1. Al cerrar cada vela, Grace le manda a Claude las velas y una captura del gráfico.
2. Claude contesta: sube, baja o no entro.
3. Grace pone la orden al abrir la vela siguiente y anota el resultado.

Puede operar sola, con el monto y la cantidad que tú pongas, o puedes manejarla con los botones y escribirle en el chat.

## Con qué piensa

![Elegir la cuenta: AWS o Claude Code](imagenes/cuenta.jpg)

Al abrirla por primera vez te pregunta qué cuenta vas a usar:

- **Claude Code**, con tu cuenta de Claude. Tiene un límite de uso.
- **AWS (Amazon Bedrock)**. Pagas lo que uses.

Cada quien usa su propia cuenta. Claude no está disponible en todos los países. Grace no guarda tus claves: usa la sesión que ya tienes en la PC.

## Correrla desde el código

Hace falta Windows y Python 3.14.

```
pip install -r requirements.txt
cd exnova
python graceding.py
```

Antes de abrirla, crea un archivo `cuenta.json` en esa misma carpeta. Con Claude Code:

```
{"tipo": "claude_code"}
```

O con AWS, usando un perfil que ya tengas en la PC:

```
{"tipo": "aws", "perfil": "tu-perfil", "region": "us-east-1"}
```

Cada plataforma tiene su carpeta: `exnova`, `iq-option` y `casatrade`.

| Archivo | Qué hace |
|---|---|
| `graceding.py` | La ventana, el gráfico y el panel de Grace |
| `grace_engine.py` | El motor: velas, señales, órdenes y resultados |
| `interfaz_grace.py` | Cómo se ve el chat |
| `cuenta_grace.py` | La conexión con Claude Code o AWS |
| `listar_activo.py` | Busca los pares y maneja el gráfico |
| `broker.py` | Lo propio de IQ Option y de CasaTrade |

En `arrancador` está el código de la animación de entrada y de la ventana para elegir la cuenta.

## Ayuda a mejorarla

Si ves un error o se te ocurre algo mejor, abre un *issue* o manda un *pull request*.

**Nunca subas tu `config.ini` ni la carpeta `web_data` después de usar el programa:** ahí queda tu sesión del bróker.

## Aviso

Grace no garantiza ganancias. Operar binarias es arriesgado y puedes perder todo lo que pongas. Empieza en la cuenta demo.

Es un programa independiente de Exnova, IQ Option, CasaTrade, Amazon y Anthropic.
