// Wishfood menu assistant widget. Streams replies from /ai/chat (newline-delimited JSON);
// all model output is rendered as plain text.
(function () {
    var toggle = document.getElementById('chat-toggle')
    var panel = document.getElementById('chat-panel')
    var log = document.getElementById('chat-log')
    var form = document.getElementById('chat-form')
    var input = document.getElementById('chat-input')
    var sendButton = form.querySelector('button')
    var history = []
    var busy = false

    function isOpen() { return !panel.classList.contains('hidden') }

    function setOpen(open) {
        panel.classList.toggle('hidden', !open)
        panel.classList.toggle('flex', open)
        toggle.setAttribute('aria-expanded', open)
        // Full-screen on phones: hide the launcher and stop the page scrolling behind
        var phone = window.innerWidth < 640
        toggle.hidden = open && phone
        document.body.style.overflow = open && phone ? 'hidden' : ''
        if (open) input.focus()
    }

    toggle.addEventListener('click', function () { setOpen(!isOpen()) })
    document.getElementById('chat-close').addEventListener('click', function () { setOpen(false) })
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && isOpen()) setOpen(false)
    })

    log.querySelectorAll('.chat-suggestions button').forEach(function (button) {
        button.addEventListener('click', function () { send(button.textContent) })
    })

    function scrollDown() { log.scrollTop = log.scrollHeight }

    function addMessage(role, text) {
        var bubble = document.createElement('div')
        bubble.className = 'chat-msg chat-' + role
        bubble.textContent = text
        log.appendChild(bubble)
        scrollDown()
        return bubble
    }

    function addProducts(products) {
        if (!products || !products.length) return
        var row = document.createElement('div')
        row.className = 'chat-products'
        products.forEach(function (p) {
            var card = document.createElement('div')
            card.className = 'chat-product'
            if (p.img) {
                var img = document.createElement('img')
                img.src = p.img
                img.alt = ''
                card.appendChild(img)
            }
            var label = document.createElement('span')
            label.textContent = p.name + ' · ₹' + p.price
            var add = document.createElement('button')
            add.type = 'button'
            add.className = 'btn btn-secondary btn-sm'
            add.textContent = 'Add'
            add.addEventListener('click', function () {
                add.disabled = true
                window.Wishfood.updateCart(p.id, 'add').then(function () { add.textContent = 'Added ✓' })
            })
            card.appendChild(label)
            card.appendChild(add)
            row.appendChild(card)
        })
        log.appendChild(row)
        scrollDown()
    }

    function handleEvent(event, bubble, state) {
        if (event.type === 'token') {
            state.text += event.text
            bubble.textContent = state.text
            scrollDown()
        } else if (event.type === 'done') {
            state.products = event.products
        }
    }

    function send(message) {
        message = message.trim()
        if (!message || busy) return
        busy = true
        sendButton.disabled = true
        input.value = ''
        addMessage('user', message)
        var bubble = addMessage('assistant', '')
        bubble.classList.add('typing')
        var state = {text: '', products: []}

        fetch('/ai/chat', {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': window.Wishfood.csrfToken},
            body: JSON.stringify({message: message, history: history}),
        })
        .then(function (res) {
            if (!res.ok) throw new Error('Chat request failed')
            var reader = res.body.getReader()
            var decoder = new TextDecoder()
            var buffer = ''
            function pump() {
                return reader.read().then(function (chunk) {
                    if (chunk.done) return
                    buffer += decoder.decode(chunk.value, {stream: true})
                    var lines = buffer.split('\n')
                    buffer = lines.pop()
                    lines.forEach(function (line) { if (line) handleEvent(JSON.parse(line), bubble, state) })
                    return pump()
                })
            }
            return pump()
        })
        .then(function () {
            addProducts(state.products)
            history.push({role: 'user', content: message}, {role: 'assistant', content: state.text})
            history = history.slice(-6)
        })
        .catch(function () {
            if (!state.text) bubble.textContent = 'Sorry, something went wrong. Please try again.'
        })
        .then(function () {
            bubble.classList.remove('typing')
            busy = false
            sendButton.disabled = false
            input.focus()
        })
    }

    form.addEventListener('submit', function (e) {
        e.preventDefault()
        send(input.value)
    })
})()
