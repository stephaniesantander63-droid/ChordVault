"""Direcciones para abrir ChordVault desde otro aparato de la misma red (el celular).

Con `python app.py 8081`, web.py escucha en todas las interfaces de la computadora (0.0.0.0), así que el servidor ya
está al alcance del celular. Lo que le faltaba a la persona era saber QUÉ escribir allá: `localhost` en el celular
apunta al propio celular, no a la computadora, y por eso no abre. Este módulo calcula la dirección de red de la
computadora y arma el aviso que se imprime al arrancar.
"""
import ipaddress
import socket
from collections.abc import Mapping, Sequence

import web.net

PUERTO_POR_OMISION = 8080  # el mismo que usa web.py cuando no se le da número de puerto


def direccion_de_escucha(argv: Sequence[str], entorno: Mapping[str, str]) -> tuple[str, int] | None:
    """(host, puerto) donde web.py va a escuchar, calculado igual que él: la variable PORT manda y, si no hay,
    el primer argumento (`8081`, `0.0.0.0:8081` o `127.0.0.1:8081`). None si no se puede saber."""
    if entorno.get("PORT"):
        try:
            return "0.0.0.0", int(entorno["PORT"])
        except ValueError:
            return None
    try:
        direccion = web.net.validaddr(argv[1] if len(argv) > 1 else "")
    except (ValueError, TypeError):
        return None
    if isinstance(direccion, tuple) and len(direccion) == 2:
        return str(direccion[0]), int(direccion[1])
    return None


def direcciones_locales() -> list[str]:
    """IPv4 privadas de esta computadora (las que sirven dentro de la red Wi-Fi de casa).

    La primera es la de la tarjeta con la que sale a la red, que casi siempre es la del Wi-Fi; después van las demás
    (adaptadores virtuales de VirtualBox, WSL, Docker o VPN), que el celular no alcanza."""
    candidatas: list[str] = []
    try:
        # UDP no envía nada al hacer connect(): solo deja que el sistema elija la tarjeta de salida.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonda:
            sonda.connect(("10.255.255.255", 1))
            candidatas.append(sonda.getsockname()[0])
    except OSError:
        pass
    try:
        candidatas.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass

    resultado: list[str] = []
    for texto in candidatas:
        try:
            ip = ipaddress.ip_address(texto)
        except ValueError:
            continue
        if ip.version == 4 and ip.is_private and not ip.is_loopback and not ip.is_link_local and texto not in resultado:
            resultado.append(texto)
    return resultado


def mensaje_de_arranque(direccion: tuple[str, int] | None, ips: Sequence[str]) -> str:
    """El aviso de la terminal: la dirección para esta computadora y la que se escribe en el celular."""
    if direccion is None:
        return ""
    host, puerto = direccion
    lineas = ["ChordVault está en marcha:",
              f"  En esta computadora:  http://localhost:{puerto}"]

    if host in ("127.0.0.1", "localhost", "::1"):
        lineas.append("  Arrancaste solo para esta computadora. Para abrirlo en el celular, inicia con: "
                      f"python app.py {puerto}")
    elif host not in ("0.0.0.0", ""):
        lineas.append(f"  En tu celular (misma red Wi-Fi):  http://{host}:{puerto}")
    elif ips:
        lineas.append(f"  En tu celular (misma red Wi-Fi):  http://{ips[0]}:{puerto}")
        for otra in ips[1:]:
            lineas.append(f"     (otra red de esta computadora, por si la anterior no abre:  http://{otra}:{puerto})")
        lineas.append("  En el celular NO escribas localhost: ahí significa el propio celular.")
        lineas.append("  Si no abre, permite Python en el Firewall de Windows para redes privadas "
                      "(README, sección 4).")
    else:
        lineas.append("  No encontré una red Wi-Fi activa. Conecta la computadora a tu Wi-Fi y vuelve a iniciar para "
                      "ver la dirección del celular (o búscala con ipconfig).")
    return "\n".join(lineas)
