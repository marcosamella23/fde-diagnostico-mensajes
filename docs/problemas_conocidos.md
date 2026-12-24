---
titulo: Problemas conocidos de Piloto (uso interno)
cliente: todos
roles: team_lead, producto
---

# Problemas conocidos de Piloto

Documento interno de producto. Lo ven solo producto y los team leads: tiene problemas que todavía no están resueltos y datos de campañas de distintos clientes. Cada problema tiene un código para poder referirlo.

## PC-01 Los follow ups no ven lo que se escribió en el paso 1

Cuando Piloto genera los pasos 2 y 3, no sabe lo que escribió en el paso 1. Si el prompt pide personalizar en esos pasos, repite la misma personalización. Cómo seguir mientras tanto: personalizar con LinkedIn solo en el paso 1 y darle a cada paso siguiente un trabajo distinto. Estado: pedido a ingeniería.

## PC-02 Un follow up salió con los datos de otro contacto de la lista

En la campaña NUB-EVT-1209 de Nubaria, el último follow up de un contacto (Nick Varga) se escribió para otra persona de la misma lista (Elena), con los datos de ella. No es un problema del prompt: la herramienta cruzó los datos de dos contactos. Cómo seguir mientras tanto: antes de aprobar, revisar que el nombre del saludo y la empresa coincidan con el contacto. Estado: reportado a ingeniería, sin fecha.

## PC-03 Cierres con día y hora para una reunión

En la campaña BRJ-VPS-NA, 29 de los 50 primeros emails y 21 de los 50 segundos cierran proponiendo un día y una hora puntuales para una reunión ("Would Tuesday at 2 p.m. ET work?"), aunque el prompt pide un llamado a la acción suave. El prompt deja la puerta abierta con "write a new one with the same intent". Cómo seguir: agregar al prompt "never propose a specific day or time".

## PC-04 El paso muestra la instrucción en lugar del mensaje

En algunos contactos, cuando el mensaje todavía no se generó, el paso muestra el texto del prompt en lugar de un email. Cómo seguir: no aprobar ese paso hasta que aparezca el mensaje.

## PC-05 No se pueden mandar imágenes ni adjuntos

Las campañas de email no permiten imágenes, gifs ni archivos adjuntos. Hay pedidos de SDRs para compartir casos de uso o slides. Está anotado como pedido de producto, con la advertencia de que puede afectar la entrega y mandar los emails a spam.
