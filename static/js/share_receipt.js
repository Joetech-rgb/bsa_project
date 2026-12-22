/* Share a receipt PDF as a real file (WhatsApp etc.).
   Usage: <button data-share-pdf="/receipts/12/pdf/" data-share-name="receipt_0000012.pdf" data-share-text="Your BSA receipt">Send on WhatsApp</button> */
document.addEventListener('click', async function (e) {
  var btn = e.target.closest('[data-share-pdf]');
  if (!btn) return;
  e.preventDefault();
  var url = btn.getAttribute('data-share-pdf');
  var name = btn.getAttribute('data-share-name') || 'receipt.pdf';
  var text = btn.getAttribute('data-share-text') || '';
  try {
    var res = await fetch(url, { credentials: 'same-origin' });
    if (!res.ok) throw new Error('fetch failed');
    var blob = await res.blob();
    var file = new File([blob], name, { type: 'application/pdf' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({ files: [file], text: text });
    } else {
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
    }
  } catch (err) {
    if (err && err.name !== 'AbortError') window.open(url, '_blank');
  }
});
