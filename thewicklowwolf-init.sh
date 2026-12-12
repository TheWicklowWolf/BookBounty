#!/bin/bash

echo -e "\033[1;32mTheWicklowWolf\033[0m"
echo -e "\033[1;34mBookBounty\033[0m"
echo "Initializing app..."

cat << 'EOF'
_____________________________________

               .-'''''-.             
             .'         `.           
            :             :          
           :               :         
           :      _/|      :         
            :   =/_/      :          
             `._/ |     .'           
          (   /  ,|...-'             
           \_/^\/||__                
       _/~  `""~`"` \_               
     __/  -'/  `-._ `\_\__           
    /    /-'`  `\   \  \-.\          
_____________________________________
Brought to you by TheWicklowWolf   
_____________________________________

If you'd like to buy me a coffee:
https://buymeacoffee.com/thewicklow

EOF

PUID=${PUID:-1000}
PGID=${PGID:-1000}

echo "-----------------"
echo -e "\033[1mRunning with:\033[0m"
echo "PUID=${PUID}"
echo "PGID=${PGID}"
echo "-----------------"

# Create the required directories with the correct permissions
echo "Setting up directories.."
export HOME=/tmp/bookbounty/home

mkdir -p \
    /bookbounty/downloads \
    /bookbounty/config \
    /bookbounty/downloaded_files \
    "${HOME}" \
    "${TMP_DIR:-/tmp/bookbounty}"

chown -R ${PUID}:${PGID} \
    /bookbounty/downloads \
    /bookbounty/config \
    /bookbounty/downloaded_files \
    "${TMP_DIR:-/tmp/bookbounty}"

SB_DRIVERS=$(python -c "import pathlib, seleniumbase; print(pathlib.Path(seleniumbase.__file__).resolve().parent / 'drivers')" 2>/dev/null)

if [ -n "${SB_DRIVERS}" ] && [ -d "${SB_DRIVERS}" ]; then
    chown -R ${PUID}:${PGID} "${SB_DRIVERS}"
    [ -f "${SB_DRIVERS}/uc_driver" ] && chmod +x "${SB_DRIVERS}/uc_driver"
fi

# Start the application with the specified user permissions
echo "Running BookBounty..."
exec gosu ${PUID}:${PGID} gunicorn src.BookBounty:app -c gunicorn_config.py
