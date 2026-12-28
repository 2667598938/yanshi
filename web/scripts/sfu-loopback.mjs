import { createServer } from 'vite'
const server = await createServer({
  server: { port: 17885, host: '127.0.0.1', strictPort: true },
  plugins: [
    {
      name: 'local-check',
      resolveId(id) {
        if (id === '/localroom.js') return id
      },
      load(id) {
        if (id === '/localroom.js')
          return `import {createApp} from 'vue'
import Room from '/src/components/RoomSfuMedia.vue'
import {roomApi} from '/src/api/index.js'
window.mountLocal=(grant)=>{roomApi.sfuToken=async()=>grant;createApp(Room,{roomId:1}).mount('#room')}`
      },
      configureServer(s) {
        s.middlewares.use((req, res, next) => {
          if (req.url === '/localcheck') {
            res.setHeader('Content-Type', 'text/html')
            res.end('<div id="room"></div><script type="module" src="/localroom.js"></script>')
          } else next()
        })
      },
    },
  ],
})
await server.listen()
