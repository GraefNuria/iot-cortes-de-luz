FROM nodered/node-red:3.1
RUN npm install --no-audit --no-fund --omit=dev node-red-contrib-postgresql@0.16.2 node-red-dashboard@3.6.6
# El flujo va dentro de la imagen (un bind mount de un solo archivo impide que Node-RED guarde al desplegar)
COPY --chown=node-red:root flows.json /data/flows.json
