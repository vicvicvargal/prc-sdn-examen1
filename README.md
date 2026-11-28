# SDN Heladerías — Orquestación de sucursales

Laboratorio académico de Victor Vargas. Desde un portal web se puede dar de alta una sucursal, cambiar sus LAN y retirarla. El portal reserva direcciones en su IPAM, Ansible configura el router por SSH y Zabbix comprueba su disponibilidad por SNMPv3. Dos hubs DMVPN permiten mantener la comunicación IPv4 e IPv6 entre sucursales cuando falla el hub principal.

Para replicarlo, empieza por la [guía de montaje](#montaje-del-laboratorio), consulta las [configuraciones de R1 a R7](#configuraciones-y-evidencias-por-router) y descarga el [ZIP del portal](portal/portal_heladerias_publico.zip). También puedes [explorar el código del portal](portal/portal_heladerias_v1/).

## Topología

![Topología de EVE-NG. R1 y R2 son hubs. R3 a R7 conectan una VPC a la red de sucursal.](imagenes/evng-topologia.png)

Ethernet0/0 de los siete routers llega al segmento compartido de VMware por la nube **Net / Cloud0**. Ethernet0/1 de cada sucursal conecta su VPC. Las máquinas **Control** y **Zabbix** están fuera de EVE-NG, en el mismo segmento que las WAN. Los nodos R6 y R7 siguieron dibujados en la topología después de la presentación. Su estado lógico se ve en el portal y en las consolas.

**Estado al cierre del 28 de noviembre de 2026.** R1 y R2 tenían vecinos de R3, R4 y R5. **R6 · Reu** se retiró durante la demo con el profesor. **R7 · Escuintla** terminó en estado **error** tras dos intentos de baja. Ambos conservaban su WAN de administración y SSH. Sus salidas de IOS muestran la LAN apagada, BGP inactivo y ausencia de túneles y asociaciones IPsec.

## Arquitectura

Control aloja el portal, el IPAM y Ansible. El portal registra la solicitud, el worker ejecuta el playbook y anota su resultado en la bitácora. Los routers intercambian rutas por BGP y reenvían el tráfico entre sucursales. Zabbix sondea los equipos desde una VM independiente.

| Componente | Función |
|---|---|
| Portal Python/Flask | Formularios, autenticación y consulta de operaciones |
| SQLite | IPAM, estados, cuarentena y cola persistente de trabajos |
| Worker Python | Ejecuta Ansible y registra resultados |
| Ansible y Jinja2 | Generan y aplican configuración por SSH |
| DMVPN / mGRE / NHRP | Overlay y descubrimiento de vecinos. Permite comunicación directa entre sucursales |
| IKEv2 / IPsec | Negociación de seguridad y protección del tráfico |
| BGP AS 65000 | Distribución de rutas IPv4/IPv6 y selección de caminos |
| Zabbix y SNMPv3 | Monitoreo de disponibilidad, recursos e interfaces |
| PostgreSQL | Base de datos independiente del servidor Zabbix |

## Plataformas y versiones comprobadas

### Máquinas virtuales

| VM | Sistema operativo | Arquitectura | IP |
|---|---|---|---|
| Control | Ubuntu 26.04.1 LTS, kernel 7.0.0-30-generic | x86-64 | 192.168.150.140/24 |
| Zabbix | Ubuntu 26.04.1 LTS, kernel 7.0.0-30-generic | x86-64 | 192.168.150.142/24 |
| EVE-NG | Versión del sistema y edición pendientes de registrar | Por confirmar | Consultar en su consola |

La RAM, las vCPU, los discos asignados a cada VM y la versión de VMware están pendientes de registrar. Las versiones anteriores describen el entorno observado en la presentación.

### Control

| Software | Versión observada |
|---|---|
| Python | 3.14.4 |
| ansible-core | 2.20.1 |
| Jinja2 | 3.1.6 |
| PyYAML | 6.0.3 |
| cisco.ios, instalación del usuario control | 11.7.1 |
| ansible.netcommon, instalación del usuario control | 8.8.0 |
| community.zabbix, instalación del sistema | 4.1.1 |

También existen versiones del sistema de cisco.ios 11.1.1 y ansible.netcommon 8.2.0. El listado de colecciones conserva ambas instalaciones. La resolución efectiva depende de las rutas y del usuario que ejecuta Ansible. Los servicios del portal se ejecutan como `control`.

### Monitoreo

| Software | Versión observada |
|---|---|
| Zabbix Server | 7.0.32 |
| Cliente PostgreSQL, psql | 18.6 |
| Apache HTTP Server | 2.4.66 |

`psql --version` identifica el cliente. Para registrar la versión exacta del motor PostgreSQL se puede ejecutar `sudo -u postgres psql -Atc 'SELECT version();'`.

Se comprobaron activos los servicios `sdn-portal`, `sdn-portal-worker`, `zabbix-server`, `apache2` y `postgresql`.

### Routers

Las consolas de R1–R7 identifican Cisco IOL L3 `I86BI_LINUX-ADVENTERPRISEK9-M`, IOS **15.7(3)M2**, cuatro interfaces Ethernet, 338969 KB de memoria reportada y 1024 KB de NVRAM. Para recrear los nodos se necesita una imagen IOL propia y autorizada.

## Red y direccionamiento

VMnet8 utiliza NAT, subred `192.168.150.0/24`, gateway `192.168.150.2` y pool DHCP `192.168.150.150–192.168.150.254`. Las WAN y los servidores del proyecto usan direcciones fijas fuera del pool. Ethernet0/0 de cada router se conecta a la nube común. Ethernet0/1 conecta su LAN y Ethernet0/2 queda disponible para una segunda LAN.

| Router | Función / sitio | WAN | Loopback0 prevista |
|---|---|---|---|
| R1 | Hub principal | 192.168.150.143 | 10.254.0.1/32 |
| R2 | Hub secundario | 192.168.150.12 | 10.254.0.2/32 |
| R3 | Mazate | 192.168.150.13 | 10.254.0.3/32 |
| R4 | Suchi | 192.168.150.14 | 10.254.0.4/32 |
| R5 | Zacapa | 192.168.150.15 | 10.254.0.5/32 |
| R6 | Reu | 192.168.150.16 | 10.254.0.6/32 |
| R7 | Escuintla, sitio de demostración | 192.168.150.17 | 10.254.0.7/32 |

| Router | VPC | LAN IPv4 | Gateway IPv4 | LAN IPv6 |
|---|---|---|---|---|
| R3 | VPC12 | 10.17.0.0/24 | 10.17.0.1 | 2001:414:3::/64 |
| R4 | VPC13 | 10.18.0.0/24 | 10.18.0.1 | 2001:414:4::/64 |
| R5 | VPC14 | 10.19.0.0/24 | 10.19.0.1 | 2001:414:5::/64 |
| R6 | VPC11 | 10.20.0.0/24 | 10.20.0.1 | 2001:414:6::/64 |
| R7 | VPC00 | 10.21.0.0/24 | 10.21.0.1 | 2001:414:7::/64 |

Las LAN y loopbacks de R6 y R7 en las tablas corresponden al plan de direccionamiento. Al cierre, ambos routers solo tenían configurada la WAN.

En una LAN aprovisionada, el router usa IPv6 `::1` y la VPC de pruebas `::10`. Las VPC usan IPv4 `.10`. Para un sitio de ID `s`, la LAN principal sigue `10.(14+s).0.0/24`. La segunda LAN opcional sigue `10.(14+s).1.0/24` y `2001:414:s:1::/64`.

### Nubes DMVPN

| Parámetro | Nube principal | Nube secundaria |
|---|---|---|
| Hub | R1 | R2 |
| Interfaz | Tunnel100 | Tunnel200 |
| Red IPv4 | 10.253.1.0/24 | 10.253.2.0/24 |
| Dirección del hub | 10.253.1.1 | 10.253.2.2 |
| Red IPv6 | 2001:DB8:100::/64 | 2001:DB8:200::/64 |
| Dirección IPv6 del hub | 2001:DB8:100::1 | 2001:DB8:200::2 |

Cada sucursal utiliza su ID como último octeto de ambas direcciones IPv4 de túnel y como identificador final de las direcciones IPv6. El transporte exterior es IPv4 y los túneles llevan IPv4 e IPv6.

## Enrutamiento y seguridad

Los routers aprovisionados participan en iBGP AS 65000. Los hubs actúan como route reflectors y aceptan vecinos dinámicos de sus respectivas redes de túnel. Cada sucursal establece una sesión con cada hub y anuncia sus LAN y su loopback IPv4. Se utiliza peso BGP 200 hacia R1 y 100 hacia R2 para preferir las rutas de R1 cuando están disponibles.

Los temporizadores BGP son 5 segundos de keepalive y 15 segundos de hold. El tiempo real de recuperación se mide durante la prueba de falla.

IKEv2 utiliza AES-CBC-256, integridad y PRF SHA256, grupo DH 14 y autenticación con clave precompartida. IPsec utiliza ESP AES-256 y `esp-sha-hmac` (HMAC-SHA1), en modo transporte. El administrador define la clave IKEv2 compartida al preparar los routers y proporciona ese mismo valor al instalar el portal.

Los túneles usan MTU 1400 y ajuste MSS IPv4 1360. Los hubs tienen NHRP redirect y las sucursales NHRP shortcut. El monitoreo utiliza SNMPv3 authPriv, autenticación SHA y privacidad AES-128. Una ACL permite las consultas desde `192.168.150.142`.

## Configuraciones y evidencias por router

Los archivos `.cfg` reúnen los bloques de `show running-config` relevantes para reconstruir el laboratorio. Los `.txt` conservan salidas de verificación y extractos de consola. Los marcadores entre `< >` sustituyen claves y hashes de la captura.

| Router | Papel en la captura final | Configuración IOS | Evidencia de consola |
|---|---|---|---|
| R1 | Hub principal. Tunnel100, vecinos dinámicos R3–R5 | [R1.cfg](routers/R1.cfg) | [R1.txt](routers/evidencias/R1.txt) |
| R2 | Hub de respaldo. Tunnel200, vecinos dinámicos R3–R5 | [R2.cfg](routers/R2.cfg) | [R2.txt](routers/evidencias/R2.txt) |
| R3 · Mazate | Sucursal activa, VPC12 | [R3.cfg](routers/R3.cfg) | [R3.txt](routers/evidencias/R3.txt) |
| R4 · Suchi | Sucursal activa, VPC13 | [R4.cfg](routers/R4.cfg) | [R4.txt](routers/evidencias/R4.txt) |
| R5 · Zacapa | Sucursal activa, VPC14 | [R5.cfg](routers/R5.cfg) | [R5.txt](routers/evidencias/R5.txt) |
| R6 · Reu | Retirada en la demo, VPC11. Configuración posterior a la baja | [R6.cfg](routers/R6.cfg) | [R6.txt](routers/evidencias/R6.txt) |
| R7 · Escuintla | Última baja en error, VPC00. Configuración de administración | [R7.cfg](routers/R7.cfg) | [R7.txt](routers/evidencias/R7.txt) |

En la captura final cada hub recibe **dos prefijos IPv4** de cada sucursal activa (la LAN y la loopback) y **un prefijo IPv6** (la LAN). En R3–R5, la última columna de los resúmenes BGP muestra **cinco prefijos IPv4 y dos IPv6 por hub**. Los recuentos cambian si se aprovisiona otra sucursal. En R6 y R7, `% BGP not active`, la salida de DMVPN sin vecinos y `No SAs found` concuerdan con las interfaces presentes en ese momento.

## Portal e historial de la demo

El administrador inicia sesión en `http://192.168.150.140:8080` con el usuario definido durante la instalación.

![Pantalla de inicio de sesión del portal SDN Heladerías](imagenes/portal_login.png)

En **Sucursales e IPAM**, el formulario reserva el ID y la WAN. El IPAM calcula el resto del direccionamiento. La casilla **Sitio mediano** añade una segunda LAN en Ethernet0/2. Debajo se ven las tres sucursales activas de la captura.

![Formulario para reservar y aprovisionar una sucursal y tarjetas de R3, R4 y R5](imagenes/portal_demo1.png)

Las tarjetas muestran dos resultados distintos. R6 figura como **retirado** y su cuarentena ya venció. R7 conserva la reserva en **error** y el portal permite reintentar la operación.

![R6 Reu retirado con cuarentena cumplida y R7 Escuintla en error](imagenes/portal_demo2.png)

La bitácora permite reconstruir la secuencia. La baja **#7** y el alta **#8** de R7 se completaron. Las bajas **#9** y **#10** de R7 terminaron en error. La baja **#11** de R6 se completó. Para diagnosticar el error concreto de R7 hay que abrir **Ver salida** en la operación fallida. La captura de la lista muestra el resultado, pero no la tarea que falló.

![Bitácora del portal con altas, reaplicaciones y bajas de R6 y R7](imagenes/portal_demo3.png)

## Monitoreo en Zabbix

En **Data collection → Hosts** se ve la plantilla `Cisco IOS by SNMP`, la WAN de cada router en el puerto 161 y las etiquetas de sitio y rol. La captura final contiene seis hosts: cinco routers (R1–R5) y el propio servidor Zabbix.

![Configuración de los hosts en Zabbix con sus interfaces SNMP y plantillas](imagenes/zabbix-configuracion-hosts.png)

En **Monitoring → Hosts**, los cinco routers aparecen habilitados y con disponibilidad SNMP en verde. **Latest data** muestra 54 elementos para cada hub y 72 por sucursal activa. Se comprobó en IOS que `zbxmonitor` pertenece al grupo de lectura `ZABBIX-GRUPO` con SHA y AES128. La ACL `ZABBIX-SNMP` registró consultas desde la VM `192.168.150.142`.

![Disponibilidad SNMP de R1 a R5 y disponibilidad del servidor Zabbix](imagenes/zabbix-monitoreo-hosts.png)

**R1, CPU y WAN.** En el último punto de la captura, la CPU registra 0 % y Ethernet0/0 recibe 3.72 Kbps y envía 4.38 Kbps.

![Gráficas de uso de CPU y tráfico de Ethernet0/0 de R1](imagenes/zabbix-r1-cpu-wan.png)

**R1, Tunnel100.** El último punto muestra 1.13 Kbps recibidos y 1.23 Kbps enviados en el túnel. La gráfica inferior corresponde a la interfaz Vo0.

![Tráfico de Tunnel100 y de la interfaz Vo0 en R1](imagenes/zabbix-r1-tunnel100.png)

## Montaje del laboratorio

### 1. Preparar VMware y EVE-NG

Recrea la topología de la imagen. Conecta Cloud0 y las NIC de Control y Zabbix a VMnet8. Asigna las IP fijas de las tablas. Crea R1–R7 con cuatro interfaces Ethernet y conecta cada VPC al Ethernet0/1 del router indicado. Comprueba desde Control que responde la WAN de cada router antes de intentar el alta por SSH. La exportación de EVE-NG y las imágenes de IOS se obtienen por separado.

### 2. Levantar los hubs y las sucursales iniciales

En un laboratorio nuevo, abre la consola de cada equipo. Prepara una copia **local** de su `.cfg` y sustituye estos marcadores antes de pegarla en modo `configure terminal`:

| Marcador | Valor para la réplica |
|---|---|
| `<CLAVE_SSH>` | Contraseña privada del usuario `ansible`, con privilegio 15. El instalador del portal solicita el mismo valor. |
| `<PSK_IKEV2>` | Clave compartida privada. Debe coincidir en hubs, sucursales y portal. |
| `<NHRP_100>` y `<NHRP_200>` | La plantilla del ZIP público usa los ejemplos `LAB100` y `LAB200`. Usa el mismo valor en IPv4 e IPv6 en todos los participantes de la nube correspondiente. Para otros valores, adapta también las dos líneas de autenticación NHRP de la plantilla antes del alta. |

Empieza por R1 y R2. Después aplica los archivos de R3, R4 y R5. En cada router recién creado, genera una clave RSA tras configurar el hostname y el dominio. Activa Ethernet0/0 en todos y Ethernet0/1 en las sucursales que deban estar operativas. Este ejemplo termina en la WAN activa y el acceso SSH listo:

```text
configure terminal
crypto key generate rsa modulus 2048
ip ssh version 2
interface Ethernet0/0
 no shutdown
end
write memory
show ip ssh
show ip interface brief
```

Para R3–R5, ejecuta además `no shutdown` dentro de `interface Ethernet0/1` y guarda. Comprueba en cada hub el registro de las sucursales con `show dmvpn`. En las sucursales, verifica que los dos hubs aparezcan `UP`. Si necesitas cotejar los valores implícitos de IOS, usa `show running-config all` sobre el túnel. En los hubs el proyecto usa NHRP redirect y en las sucursales shortcut para IPv4 e IPv6.

R6 y R7 tienen archivos de administración que reproducen el cierre de la demo. Para levantar una sucursal completa se utiliza el portal. Al inicializar una base nueva, el IPAM importa R3–R6 como sitios iniciales. Si quieres **repetir la baja de R6 desde un sitio activo**, aprovisiona primero R6 mediante **Reaplicar** y verifica sus vecinos. Para probar el alta de R7 basta con su WAN y SSH. El inventario inicial de SQLite y el estado real de un router se verifican por separado.

### 3. Preparar Zabbix y verificar SNMPv3

En su VM, configura Zabbix Server con PostgreSQL y Apache. En el laboratorio se usó una base llamada `zabbix` en `localhost:5432`, esquema `public`. Abre el frontend en `http://192.168.150.142/zabbix/` y comprueba que puedes iniciar sesión. El instalador del portal pide la contraseña del usuario **Admin de Zabbix** para la API. La cuenta de PostgreSQL se configura por separado.

Para los equipos que configures desde los `.cfg`, crea el usuario SNMPv3 después de configurar la vista, el grupo y la ACL. Sustituye las dos claves por valores privados. La definición de usuario se comprueba con `show snmp user`.

```text
configure terminal
snmp-server user zbxmonitor ZABBIX-GRUPO v3 auth sha <CLAVE_AUTH_SNMP> priv aes 128 <CLAVE_PRIV_SNMP>
end
write memory
show snmp user
show access-lists ZABBIX-SNMP
```

Registra los hubs y las sucursales iniciales en **Data collection → Hosts**. Utiliza el nombre técnico del router (por ejemplo `R1`), su WAN, interfaz SNMP en UDP/161, SNMPv3 con `authPriv`, usuario `zbxmonitor`, autenticación SHA-1, privacidad AES-128 y la plantilla `Cisco IOS by SNMP`. El alta de una sucursal desde el portal automatiza el registro de ese host en el grupo **Sucursales**. Comprueba la disponibilidad y las métricas en **Monitoring → Hosts → Latest data**.

### 4. Instalar el portal en una VM Control nueva

El repositorio ofrece el [ZIP instalable](portal/portal_heladerias_publico.zip), el [instalador](portal/portal_heladerias_v1/install.sh), los playbooks de [alta](portal/portal_heladerias_v1/ansible/alta.yml) y [baja](portal/portal_heladerias_v1/ansible/retirar.yml) y la [plantilla IOS](portal/portal_heladerias_v1/ansible/roles/sucursal/templates/spoke.j2). La edición pública se preparó a partir del paquete disponible `portal_heladerias_v1`. Usa valores de ejemplo en las dos líneas de autenticación NHRP de la plantilla. La correspondencia exacta con el archivo llamado `portal_heladerias_v2.zip` en Control queda por confirmar.

Desde la raíz de una copia de este repositorio en Control, ejecuta como usuario `control` con acceso a sudo:

```bash
mkdir -p "$HOME/sdn-heladerias"
python3 -m zipfile -e portal/portal_heladerias_publico.zip "$HOME/sdn-heladerias"
cd "$HOME/sdn-heladerias/portal_heladerias_v1"
bash install.sh
systemctl is-active sdn-portal sdn-portal-worker
```

El instalador configura dependencias, solicita las credenciales privadas y crea los dos servicios systemd. Abre `http://192.168.150.140:8080` y usa el usuario y la contraseña elegidos para el portal. En la instalación original de Control también estaban `inventory.ini`, `base_routers.yml`, `dmvpn.yml`, `bgp_lan.yml`, `ipv6.yml`, `snmpv3.yml`, `registrar_zabbix.yml` y `zabbix_api.ini`. Esos archivos históricos eran independientes del paquete del portal. El montaje anterior utiliza las configuraciones publicadas en este repositorio.

## IPAM y ciclo de vida

El IPAM calcula LAN, loopback y túneles a partir del ID del sitio, valida la WAN indicada y evita reservas duplicadas. No actúa como servidor DHCP. Los sitios nuevos utilizan WAN inferiores a `.150`, respetando las direcciones reservadas.

- **Alta:** reserva recursos, aplica configuración, verifica BGP e IKEv2 y registra el host en Zabbix.
- **Cambio:** modifica nombre o habilita/retira una segunda LAN mediante la opción de sitio mediano.
- **Reaplicar:** solicita nuevamente el estado esperado. Sin diferencias, debe terminar con `changed=0`.
- **Baja:** retira servicios de la sucursal, verifica su desaparición de los hubs y elimina el host de Zabbix. Conserva WAN y SSH para administración.
- **Cuarentena:** tras una baja correcta, conserva los recursos reservados una hora. Después permite reutilizarlos.
- **Error:** conserva las reservas y registra el fallo para permitir reintento.

El estado retirado permanece como historial. Reutilizar una WAN requiere coordinar el nodo físico o virtual que aún la conserva.

## Demostración en vivo

Para repetir la secuencia desde cero, usa un laboratorio en el que el ID 7 esté libre. En el estado final mostrado, **Reintentar operación** sobre R7 vuelve a intentar la baja pendiente. Abre la bitácora, comprueba la tarea fallida y verifica el resultado antes de reutilizar el ID tras la cuarentena.

### 1. Alta de R7

Con R7 accesible por SSH en `192.168.150.17`, crear el sitio Escuintla, ID 7, WAN `192.168.150.17`, con sitio mediano desmarcado. Si fue retirado anteriormente, esperar a que termine su cuarentena.

Para la prueba entre LAN, configura también VPC13 en R4 con `ip 10.18.0.10/24 10.18.0.1`, `ip 2001:414:4::10/64` y `save`. En ambas VPC, comprueba con `show ipv6` que hay router IPv6 por defecto aprendido por RA. En VPC00, conectada a Ethernet0/1 de R7, ejecuta:

```text
ip 10.21.0.10/24 10.21.0.1
ip 2001:414:7::10/64
save
ping 10.18.0.10
ping 2001:414:4::10
```

En R7:

```text
enable
terminal length 0
show dmvpn
show ip bgp summary
show bgp ipv6 unicast summary
show crypto ikev2 sa
```

Esperar vecinos DMVPN UP, ambos vecinos BGP establecidos y sesiones IKEv2 READY con los hubs. Mostrar R7 en Zabbix y datos recientes tras las primeras consultas. Reaplicar sin cambiar campos y comprobar `changed=0`.

### 2. Falla del hub principal

Con R7 activa, registra el camino hacia la LAN de R4 antes de la falla. También puedes ejecutar estas dos consultas desde R3, que fue el observador en la prueba de respaldo documentada:

```text
show ip route 10.18.0.0
show ipv6 route 2001:414:4::/64
```

En VPC00:

```text
ping 10.18.0.10 -t
```

Detener únicamente R1 desde EVE-NG e iniciar cronómetro. En R7, repetir las consultas de BGP y rutas hasta comprobar que R2 permanece establecido y los siguientes saltos cambian a `10.253.2.4` y `2001:DB8:200::4`. Registra el tiempo. El objetivo de aceptación es 45 segundos o menos.

Un túnel directo entre sucursales puede mantener el ping sin pérdidas. Demostrar también el cambio de rutas. Detener el ping con Ctrl+C y probar IPv6. Restaurar R1 y verificar la recuperación de sus sesiones y preferencia.

En la prueba anterior realizada desde R3, la tabla de rutas hacia **R4 · Suchi** mostró estos valores. El vecino BGP que anunció la ruta y el siguiente salto hacia R4 aparecen en campos distintos de IOS.

| Lectura en R3 | Con R1 fuera | Después de recuperar R1 |
|---|---|---|
| Vecino BGP que anunció `10.18.0.0/24` | `10.253.2.2` (R2) | `10.253.1.1` (R1) |
| Siguiente salto IPv4 de esa ruta | `10.253.2.4` | `10.253.1.4` |
| Siguiente salto para `2001:414:4::/64` | `2001:DB8:200::4` | `2001:DB8:100::4` |

### 3. Baja de una sucursal

En la presentación se retiró **R6 · Reu**. Para repetir la prueba, parte del sitio activo, elige **Retirar sucursal**, confirma su identificador y abre **Ver salida** en la bitácora. Si usas R7 recién creada para este ejercicio, confirma R7. En la consola del router seleccionado ejecuta:

```text
show ip interface brief
show running-config | section router bgp
show running-config | section interface Tunnel
```

Verificar la retirada de túneles, loopback y BGP, conservando la WAN de administración. Consultar `show dmvpn` y `show ip bgp summary` en ambos hubs, esperar la expiración de entradas dinámicas y comprobar que el router retirado desaparece de Zabbix. Mostrar en el portal su estado retirado y la cuarentena.

## Operación y diagnóstico

En Control:

```bash
systemctl is-active sdn-portal sdn-portal-worker
sudo systemctl status sdn-portal sdn-portal-worker --no-pager
sudo journalctl -u sdn-portal -n 60 --no-pager
sudo journalctl -u sdn-portal-worker -n 60 --no-pager
```

En Zabbix:

```bash
systemctl is-active zabbix-server apache2 postgresql
sudo journalctl -u zabbix-server -n 60 --no-pager
```

En un router:

```text
show ip interface brief
show ip ssh
show dmvpn
show ip nhrp
show ipv6 nhrp
show ip bgp summary
show bgp ipv6 unicast summary
show crypto ikev2 sa
show crypto ipsec sa
```

En BGP, un número en State/PfxRcd indica sesión establecida y prefijos recibidos. `Active` indica que la sesión aún no está establecida. Para verificar el enrutamiento y el cifrado, correlaciona esa salida con los vecinos BGP y los contadores de `show crypto ipsec sa`.

## Resultados comprobados y pendientes

| Prueba | Evidencia disponible del laboratorio |
|---|---|
| Alta de R7 y registro en Zabbix | Ejecución sin errores y pings exitosos |
| Reaplicación de R7 | R7 y Zabbix con changed=0 |
| Baja de R6 durante la presentación | Operación #11 completada, tarjeta retirada y consola con WAN y SSH |
| Historial de baja de R7 | Operación #7 completada. Tras una nueva alta, las bajas #9 y #10 quedaron en error |
| BGP y seguridad con ambos hubs | Vecinos establecidos y sesiones IKEv2 READY |
| Comunicación IPv4 e IPv6 | Pings exitosos entre sucursales |
| Respaldo por R2 y recuperación de R1 | Cambio de rutas observado. Falta tiempo exacto medido |
| Servicios Control y Zabbix | Confirmados activos el 28 de noviembre de 2026 |
| Paquetes de 1400 bytes con DF | Pendiente de adjuntar evidencia |
| Camino directo con traceroute | Pendiente de adjuntar evidencia |
| Cambio a sitio mediano y regreso | Implementado, con la captura de la prueba pendiente |

La plantilla base de Zabbix proporciona monitoreo de interfaces, incluidos túneles, pero está pendiente la vigilancia específica de estados BGP. La red observada utiliza tablas globales (`fvrf/ivrf none/none`): FVRF y la ubicación de servidores dentro del overlay no están implementadas. Los servidores actuales están en la red WAN/administración.

Queda completar la información de recursos de las VMs, exportar la topología de EVE-NG y adjuntar evidencias de aceptación.

## Archivos locales

En Control, `runtime/ipam.sqlite3` conserva el IPAM y los trabajos. `runtime/jobs/` contiene las bitácoras y `runtime/secrets.json` guarda las credenciales locales. Conserva esos datos fuera del repositorio. Para respaldar la base de forma coherente, usa la API de backup de SQLite o detén los servicios durante la copia.

El repositorio distribuye las capturas en `imagenes/`, el código y el ZIP instalable en `portal/`, las configuraciones IOS en `routers/` y las salidas de los comandos en `routers/evidencias/`.
