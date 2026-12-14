// Wishfood site behaviour: mobile nav, toasts, and in-place cart updates.
(function () {
    var csrfToken = document.querySelector('meta[name="csrf-token"]').content

    // ----- Header (same behaviour as the mansi-portfolio Header.tsx) -----
    var header = document.querySelector('[data-header]')
    var nav = header.querySelector('[data-nav]')
    var pill = header.querySelector('[data-nav-pill]')
    var menuButton = header.querySelector('[data-menu-button]')
    var menu = header.querySelector('[data-menu]')
    var row = header.querySelector('.header-row')
    var search = header.querySelector('[data-search]')
    var searchInput = search.querySelector('input')
    var searchButton = header.querySelector('[data-search-open]')
    var state = {scrolled: false, menu: false, search: false}

    // Stronger border and shadow once the page scrolls or a panel is open
    function raise() {
        header.toggleAttribute('data-raised', state.scrolled || state.menu || state.search)
    }
    function onScroll() {
        state.scrolled = window.scrollY > 8
        raise()
    }
    window.addEventListener('scroll', onScroll, {passive: true})
    onScroll()

    // A tinted glass pill rests on the current page's link and glides to the hovered or focused one
    function movePill(target, instant) {
        if (instant) pill.style.transition = 'none'
        pill.style.transform = 'translateX(' + (target ? target.offsetLeft : 0) + 'px)'
        pill.style.width = (target ? target.offsetWidth : 0) + 'px'
        pill.style.opacity = target ? '1' : '0'
        if (instant) {
            void pill.offsetWidth  // apply the jump before restoring the transition
            pill.style.transition = ''
        }
    }
    function currentLink() { return nav.querySelector('[aria-current="page"]') }
    nav.querySelectorAll('a').forEach(function (link) {
        link.addEventListener('mouseenter', function () { movePill(link) })
        link.addEventListener('focus', function () { movePill(link) })
    })
    nav.addEventListener('mouseleave', function () { movePill(currentLink()) })
    nav.addEventListener('focusout', function (e) { if (!nav.contains(e.relatedTarget)) movePill(currentLink()) })
    movePill(currentLink(), true)
    window.addEventListener('resize', function () { movePill(currentLink(), true) })
    if (document.fonts) document.fonts.ready.then(function () { movePill(currentLink(), true) })

    // On phones the bar grows downward to hold the menu
    function setMenu(open) {
        state.menu = open
        menu.toggleAttribute('data-open', open)
        menu.inert = !open
        menuButton.setAttribute('aria-expanded', open)
        menuButton.setAttribute('aria-label', open ? 'Close menu' : 'Open menu')
        raise()
    }
    menuButton.addEventListener('click', function () { setMenu(!state.menu) })
    menu.addEventListener('click', function (e) { if (e.target.closest('a')) setMenu(false) })
    window.matchMedia('(min-width: 768px)').addEventListener('change', function (e) { if (e.matches) setMenu(false) })

    // Search takes over the bar in place
    function setSearch(open) {
        if (open === state.search) return
        state.search = open
        if (open) setMenu(false)
        header.toggleAttribute('data-search-open', open)
        search.inert = !open
        row.inert = open
        searchButton.setAttribute('aria-expanded', open)
        raise()
        if (open) {
            searchInput.focus({preventScroll: true})  // it is already in view; scroll-padding would jump the page
        } else {
            searchButton.focus({preventScroll: true})
        }
    }
    searchButton.addEventListener('click', function () { setSearch(true) })
    search.querySelector('[data-search-close]').addEventListener('click', function () { setSearch(false) })
    // Clicking anywhere outside the header closes search
    document.addEventListener('pointerdown', function (e) { if (state.search && !header.contains(e.target)) setSearch(false) })

    // Ctrl/Cmd+K or "/" opens search from anywhere; Escape closes the menu and search
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            if (state.menu) { setMenu(false); menuButton.focus() }
            if (state.search) setSearch(false)
            return
        }
        var typing = e.target instanceof HTMLElement && e.target.closest('input, textarea, select, [contenteditable]')
        var wantsSearch = ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') || (e.key === '/' && !typing)
        if (!wantsSearch) return
        e.preventDefault()
        setSearch(true)
    })

    // Close the open account menu when clicking elsewhere
    document.addEventListener('click', function (e) {
        document.querySelectorAll('.user-menu[open]').forEach(function (userMenu) {
            if (!userMenu.contains(e.target)) userMenu.removeAttribute('open')
        })
    })

    // ----- Toasts -----
    var toastStack = document.getElementById('toasts')

    function dismiss(toast) {
        toast.classList.add('hide')
        setTimeout(function () { toast.remove() }, 300)
    }

    function arm(toast) {
        toast.querySelector('button').addEventListener('click', function () { dismiss(toast) })
        setTimeout(function () { dismiss(toast) }, 5000)
    }

    function toast(text, level) {
        var el = document.createElement('div')
        el.className = 'toast ' + (level || 'success')
        el.setAttribute('role', 'status')
        var p = document.createElement('p')
        p.textContent = text
        var close = document.createElement('button')
        close.type = 'button'
        close.setAttribute('aria-label', 'Dismiss')
        close.innerHTML = '&times;'
        el.appendChild(p)
        el.appendChild(close)
        toastStack.appendChild(el)
        arm(el)
    }

    toastStack.querySelectorAll('.toast').forEach(arm)

    // ----- Cart -----
    function setText(selector, value) {
        document.querySelectorAll(selector).forEach(function (el) { el.textContent = value })
    }

    function applyCart(productId, data) {
        var badge = document.getElementById('cart-count')
        if (badge) {
            badge.textContent = data.cartItem
            badge.dataset.count = data.cartItem
            badge.classList.remove('bump')
            void badge.offsetWidth  // restart the animation
            badge.classList.add('bump')
        }
        document.querySelectorAll('.qty-control[data-product-id="' + productId + '"]').forEach(function (control) {
            control.dataset.qty = data.quantity
            control.querySelector('.qty').textContent = data.quantity
        })
        setText('[data-line-total="' + productId + '"]', '₹' + data.lineTotal)
        setText('[data-cart-total]', '₹' + data.cartTotal)
        setText('[data-cart-count]', data.cartItem)

        // On the cart page, a newly added recommendation needs a full line: reload to render it
        var cartPage = document.querySelector('[data-cart-page]')
        if (cartPage && data.quantity > 0 && !document.querySelector('.cart-line[data-product-id="' + productId + '"]')) {
            window.location.reload()
        }

        // On the cart page, drop removed lines; show the empty state when nothing is left
        if (data.quantity === 0) {
            document.querySelectorAll('.cart-line[data-product-id="' + productId + '"]').forEach(function (line) { line.remove() })
            if (document.querySelector('[data-cart-page]') && data.cartItem === 0) window.location.reload()
        }
    }

    function updateCart(productId, action) {
        if (document.body.dataset.authenticated !== 'true') {
            window.location.href = '/Account/login'
            return Promise.resolve()
        }
        return fetch('/store/update_item', {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken},
            body: JSON.stringify({productId: productId, action: action}),
        })
        .then(function (res) {
            if (!res.ok) throw new Error('Cart update failed')
            return res.json()
        })
        .then(function (data) {
            applyCart(productId, data)
            if (action === 'add' && data.quantity === 1) toast(data.productName + ' added to your cart')
            return data
        })
        .catch(function () { toast('Could not update your cart. Please try again.', 'error') })
    }

    document.addEventListener('click', function (e) {
        var button = e.target.closest('[data-cart-action]')
        if (!button) return
        var control = button.closest('[data-product-id]')
        control.classList.add('busy')
        updateCart(control.dataset.productId, button.dataset.cartAction).then(function () {
            control.classList.remove('busy')
        })
    })

    window.Wishfood = {csrfToken: csrfToken, updateCart: updateCart, toast: toast}
})()
