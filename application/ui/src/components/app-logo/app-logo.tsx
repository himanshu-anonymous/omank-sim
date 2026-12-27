import { Flex, Link } from '@geti-ui/ui';

import { ReactComponent as OmankLogo } from '../../assets/icons/omank-logo.svg';
import { paths } from '../../router';

export const AppLogo = () => {
    return (
        <Link href={paths.projects.index({})} isQuiet variant='overBackground' marginEnd='size-200'>
            <Flex gap='size-200' alignItems={'center'}>
                <OmankLogo />
                <span style={{ whiteSpace: 'nowrap', fontWeight: 'bold', textDecoration: 'none' }}>Omank</span>
            </Flex>
        </Link>
    );
};
