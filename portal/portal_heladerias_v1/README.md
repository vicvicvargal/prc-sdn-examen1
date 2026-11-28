# Portal SDN Heladerías — versión 1

Aplicación local para la VM Control 192.168.150.140. Flask sirve el portal;
SQLite implementa el IPAM y la cola persistente; un worker ejecuta Ansible.
No sustituye los playbooks que ya tienes ni modifica los hubs durante un alta.

## Alcance

- Alta de sucursal: reserva ID/WAN/loopback/LAN/túneles; aplica IKEv2/IPsec,
  DMVPN dual stack, BGP y SNMPv3; comprueba vecinos y registra el host en Zabbix.
- Cambio: nombre y habilitación/retiro de segunda LAN (sitio mediano).
- Reaplicar: ejecuta nuevamente el alta para comprobar convergencia e idempotencia.
- Baja: retira LAN, túneles, BGP, perfiles del proyecto y usuario SNMP; conserva
  WAN/SSH; comprueba expiración de los vecinos en los hubs; elimina el host de
  Zabbix; pone el ID y sus direcciones en cuarentena por una hora.
- Error: conserva las reservas; muestra bitácora y permite reintentar.
- Las operaciones están serializadas; las reservas usan transacciones SQLite.

R3–R6 se importan con nombres Mazate/Suchi/Zacapa/Reu y WAN .13/.14/.15/.16.
R1 y R2 permanecen en Zabbix tal como ya se registraron. El portal no los elimina.

## Requisitos existentes del laboratorio

- Hubs configurados para vecinos dinámicos IPv4/IPv6, R1 .143 y R2 .12.
- Zabbix en .142, API bajo /zabbix, usuario Admin y plantilla Cisco IOS by SNMP.
- Cada router nuevo es Cisco IOS IOL 15.7(3)M2 o compatible, previamente accesible
  por SSH, con usuario ansible de privilegio 15, WAN fija en Ethernet0/0 y hostname
  R<ID>. Sin esta conexión inicial Ansible no puede configurar el dispositivo.
- Ethernet0/1 es la LAN principal; Ethernet0/2 se reserva para segunda LAN.
- VMnet8 tiene DHCP .150–.254; el portal solo admite nuevas WAN inferiores a .150.
- Las claves IKEv2 y SNMP ingresadas al instalar deben coincidir con las actuales.

## Instalar en Control

1. Descomprime el ZIP dentro de ~/sdn-heladerias.
2. Ejecuta, como usuario control (sin sudo delante):

```bash
cd ~/sdn-heladerias/portal_heladerias_v1
bash install.sh
```

El instalador pide credenciales actuales de SSH, IKEv2, Zabbix y SNMPv3,
además de usuario/contraseña nuevos para el portal. Las claves no se muestran
al escribir. Se guardan en runtime/secrets.json con permiso 600 y fuera de git.
Mantiene credenciales y base de datos si se ejecuta nuevamente.

Abre http://192.168.150.140:8080 e inicia sesión con el usuario elegido.
Los servicios sdn-portal y sdn-portal-worker se inician al encender Control.

## Demostración R7

Crea un nodo Cisco del mismo tipo que R3. Conecta Ethernet0/0 a Management(Cloud0)
y Ethernet0/1 a un nuevo VPCS. En la consola del router configura este bootstrap:

```text
enable
configure terminal
hostname R7
no service config
no ip domain-lookup
ip domain-name heladerias.lab
interface Ethernet0/0
 ip address 192.168.150.17 255.255.255.0
 no shutdown
exit
```

Agrega `username ansible privilege 15 secret <tu contraseña SSH>`, genera las
claves con `crypto key generate rsa modulus 2048` y termina:

```text
ip ssh version 2
line vty 0 4
 login local
 transport input ssh
end
write memory
```

En el portal crea nombre Escuintla, ID 7, WAN 192.168.150.17, sitio pequeño.
Al finalizar debe aparecer activo y R7 debe existir en Zabbix.
En el VPCS conectado a R7:

```text
ip 10.21.0.10/24 10.21.0.1
ip 2001:414:7::10/64
save
ping 10.17.0.10
ping 2001:414:3::10
```

Selecciona Reaplicar / comprobar para obtener la segunda ejecución y revisa
changed=0 en la bitácora. Esta prueba debe hacerse sobre los routers reales del
laboratorio; no se afirma que esté aprobada por las pruebas locales del software.
Si hay cambios repetidos, conserva el log para corregir la normalización IOS.

Prueba luego habilitar segunda LAN, comprueba 10.21.1.1 y 2001:414:7:1::1,
y vuelve a sitio pequeño para comprobar que retira los anuncios correspondientes.

Para la baja escribe R7 en su formulario de confirmación. La operación puede tardar
hasta unos minutos mientras expira NHRP. El IPAM solo libera el sitio después de
verificar la retirada y quitar el host de Zabbix. Un fallo mantiene las reservas.
La WAN del bootstrap no vuelve al pool DHCP: se conserva para gestionar el nodo.

## Bitácora, datos y respaldo

- runtime/ipam.sqlite3: estado IPAM, operaciones y datos de las sucursales.
- runtime/jobs/<id>/ansible.log: resultado de cada ejecución.
- runtime/jobs/<id>/inventory.json: inventario generado sin claves.
- private.json contiene variables secretas solo durante la ejecución; se elimina
  al terminar. runtime completo debe permanecer privado y fuera de git.
- Los registros de sitios retirados se mantienen como historial. Cumplida una hora
  su ID y WAN pueden reservarse otra vez; los jobs conservan su payload histórico.

Para un respaldo coherente usa la API backup de SQLite o detén ambos servicios
antes de copiar runtime. Guarda también secrets.json en un lugar privado.

```bash
sudo systemctl status sdn-portal sdn-portal-worker --no-pager
sudo journalctl -u sdn-portal-worker -n 60 --no-pager
sudo journalctl -u sdn-portal -n 60 --no-pager
```

## Validación realizada y pendientes del proyecto

Se probaron localmente: cálculo IPAM, duplicados, rechazo de direcciones
reservadas/DHCP, reservas concurrentes, retención ante errores, cuarentena,
reintentos, cambios de tamaño, inventario por sitio, autenticación, CSRF y escape
HTML. Se revisan sintaxis Python, YAML, shell y renderizado de la plantilla.
El paquete no tiene acceso a las VMs del usuario: el alta y la baja completas,
la idempotencia IOS y la operación de los servicios deben comprobarse en Control.

Este paquete todavía no cierra toda la entrega del curso. Quedan por documentar
o completar: vigilancia específica de estados BGP (la plantilla base sí descubre
interfaces de túnel), la solución SNMP en FVRF/ubicación overlay de los servidores,
medición exacta de failover <=45 s, MTU/DF 1400, evidencia de shortcut, export EVE,
repositorio y documento técnico. La red actual muestra fvrf/ivrf none/none.
El enunciado menciona OSPF en un párrafo y BGP en el ciclo de vida y las pruebas;
este paquete conserva el BGP ya implementado y probado en la conversación.

Antes de publicar el repositorio revisa también los YAML antiguos de tu proyecto:
este ZIP excluye sus secretos, pero no limpia contraseñas que ya existían allí.

## Referencias

- https://docs.ansible.com/projects/ansible/latest/collections/cisco/ios/ios_config_module.html
- https://docs.ansible.com/projects/ansible/latest/collections/community/zabbix/zabbix_host_module.html
- https://flask.palletsprojects.com/en/stable/deploying/gunicorn/

## Pruebas locales opcionales

Con Flask, PyYAML, Jinja2 y pytest instalados:

```bash
python3 -m pytest -q
```
