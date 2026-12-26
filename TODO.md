# TODO

1. ~~Blinda el contrato con un test que compare las constantes de protocol.py y audio_protocol.dart, o un archivo de protocolo compartido (JSON/YAML) del que se generen~~.
2. ~~Extrae y testea la lógica de heartbeat/reconexión del emisor~~.
3. Documenta la parte de sistemas en el README con un apartado "Concurrency & buffering" explicando prebúfer, descarte por retraso y por qué se usa callback en vez de escritura bloqueante. Es lo que más impresiona de este proyecto y hoy está solo en comentarios.
